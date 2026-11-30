import uuid
from argparse import ArgumentParser

from django.core.management.base import BaseCommand, CommandError

from platform_api.data_deletion_processing import process_candidate_deletion


class Command(BaseCommand):
    help = "Close access and clear candidate projections for an approved deletion request."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--request-id", type=uuid.UUID, required=True)
        parser.add_argument("--actor-id", type=uuid.UUID, required=True)
        parser.add_argument("--confirm", action="store_true")

    def handle(
        self, *, request_id: uuid.UUID, actor_id: uuid.UUID, confirm: bool, **options: object
    ) -> None:
        if not confirm:
            raise CommandError("Review the request and supply --confirm to close the account.")
        try:
            changed = process_candidate_deletion(request_id=request_id, actor=actor_id)
        except (ValueError, PermissionError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(
            "Candidate access closed." if changed else "Candidate access already closed."
        )
