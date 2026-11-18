import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from contexts.identity.services import create_verified_demo_identity
from contexts.labs.models import LabCleanupRequest, LabSecurityAlert, LabSession, LabTemplate
from contexts.labs.services import create_session, finish_session, reconcile_cleanup
from contexts.labs.tasks import process_cleanup_task


class Command(BaseCommand):
    help = "Drive the destructive worker cleanup chaos test without printing credentials."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("action", choices=["prepare", "dispatch", "reconcile", "verify"])
        parser.add_argument("--cleanup-id")

    def handle(self, *args: object, **options: object) -> None:
        action = str(options["action"])
        raw_cleanup_id = options.get("cleanup_id")
        if action == "prepare":
            self._prepare()
            return
        if not raw_cleanup_id:
            raise CommandError("--cleanup-id is required")
        cleanup_id = str(raw_cleanup_id)
        cleanup = LabCleanupRequest.objects.select_related("session").get(id=cleanup_id)
        if action == "dispatch":
            process_cleanup_task.delay(str(cleanup.id))
            self.stdout.write(str(cleanup.id))
        elif action == "reconcile":
            cleanup.deadline_at = timezone.now() - timedelta(seconds=1)
            cleanup.save(update_fields=["deadline_at", "updated_at"])
            reconcile_cleanup()
            self.stdout.write(str(cleanup.id))
        else:
            self._verify(cleanup)

    def _prepare(self) -> None:
        template = LabTemplate.objects.get(slug="shop-lab")
        user_id = create_verified_demo_identity(
            email=f"chaos-{uuid.uuid4().hex}@example.invalid",
            locale="uz-Latn-UZ",
        )
        session, launch_token = create_session(
            user_id=user_id,
            template_id=template.id,
            idempotency_key=uuid.uuid4(),
        )
        body = urllib.parse.urlencode({"launch_token": launch_token}).encode()
        request = urllib.request.Request(
            f"{settings.LAB_INTERNAL_BASE_URL}/launch", data=body, method="POST"
        )
        opener = urllib.request.build_opener(urllib.request.HTTPRedirectHandler())
        with opener.open(request, timeout=10):
            pass
        finish_session(user_id=user_id, session_id=session.id)
        cleanup = LabCleanupRequest.objects.get(session=session)
        self.stdout.write(str(cleanup.id))

    def _verify(self, cleanup: LabCleanupRequest) -> None:
        cleanup.refresh_from_db()
        cleanup.session.refresh_from_db()
        request = urllib.request.Request(
            f"{settings.LAB_INTERNAL_BASE_URL}/internal/sessions/{cleanup.session_id}",
            headers={"X-Lab-Internal-Key": settings.LAB_INTERNAL_KEY},
        )
        try:
            urllib.request.urlopen(request, timeout=5)
            runtime_exists = True
        except urllib.error.HTTPError as exc:
            runtime_exists = exc.code != 404
        alert_exists = LabSecurityAlert.objects.filter(
            session_id=cleanup.session_id, kind="lab_cleanup_deadline_missed"
        ).exists()
        valid = (
            cleanup.state == LabCleanupRequest.State.SUCCEEDED
            and cleanup.session.state == LabSession.State.DESTROYED
            and not cleanup.session.access_token_digest
            and not runtime_exists
            and alert_exists
        )
        if not valid:
            raise CommandError("cleanup chaos invariant failed")
        self.stdout.write("cleanup destroyed runtime and emitted deadline alert")
