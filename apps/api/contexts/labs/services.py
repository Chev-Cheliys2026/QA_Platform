import hashlib
import hmac
import json
import random
import secrets
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from typing import Protocol

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from contexts.identity.selectors import lock_active_user
from contexts.labs.models import (
    LabCleanupRequest,
    LabDefect,
    LabReset,
    LabSecurityAlert,
    LabSession,
    LabSessionDefect,
    LabTemplate,
    LabTraceEvent,
)
from contexts.labs.selectors import overdue_cleanup_requests, session_for_user
from contexts.notifications.services import enqueue_event


class InvalidLabTokenError(Exception):
    pass


class InvalidTransitionError(Exception):
    pass


class LabLockedError(Exception):
    pass


class QuotaExceededError(Exception):
    pass


class ResetLimitError(Exception):
    pass


class IdempotencyMismatchError(Exception):
    pass


class InvalidTraceError(Exception):
    pass


class RuntimeCleaner(Protocol):
    def destroy(self, session_id: uuid.UUID) -> None: ...


class HttpRuntimeCleaner:
    def destroy(self, session_id: uuid.UUID) -> None:
        request = urllib.request.Request(
            f"{settings.LAB_INTERNAL_BASE_URL}/internal/sessions/{session_id}",
            method="DELETE",
            headers={"X-Lab-Internal-Key": settings.LAB_INTERNAL_KEY},
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                if response.status != 204:
                    raise RuntimeError("lab_cleanup_failed")
        except urllib.error.URLError as exc:
            raise RuntimeError("lab_cleanup_unreachable") from exc


def _digest(value: str) -> str:
    return hmac.new(settings.LAB_TOKEN_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def _signed_launch_token(session_id: uuid.UUID) -> str:
    message = f"{session_id}.launch"
    signature = hmac.new(
        settings.LAB_TOKEN_KEY.encode(), message.encode(), hashlib.sha256
    ).hexdigest()
    return f"{message}.{signature}"


class BookingCheckUnavailableError(Exception):
    pass


def run_booking_check(*, user_id: uuid.UUID, session_id: uuid.UUID, hours: int) -> str:
    session = session_for_user(session_id, user_id)
    if session.template_version.template.slug != "booking-lab":
        raise LabSession.DoesNotExist
    if session.ttl_expires_at <= timezone.now() or session.state not in (
        LabSession.State.PROVISIONING,
        LabSession.State.RUNNING,
        LabSession.State.PAUSED,
    ):
        raise InvalidTransitionError
    payload: dict[str, object] = {"session_id": str(session_id), "hours": hours}
    if session.state == LabSession.State.PROVISIONING:
        payload["launch_token"] = _signed_launch_token(session_id)
    request = urllib.request.Request(
        f"{settings.LAB_INTERNAL_BASE_URL}/internal/booking-check",
        method="POST",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Lab-Internal-Key": settings.LAB_INTERNAL_KEY,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=18) as response:
            result = json.load(response).get("result")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise BookingCheckUnavailableError from exc
    if result not in ("cancelled", "blocked"):
        raise BookingCheckUnavailableError
    return str(result)


def _seed_for(user_id: uuid.UUID, version_id: uuid.UUID, key: uuid.UUID) -> int:
    message = f"{user_id}:{version_id}:{key}"
    digest = hmac.new(settings.LAB_TOKEN_KEY.encode(), message.encode(), hashlib.sha256).digest()
    return int.from_bytes(digest[:8], "big") & ((1 << 63) - 1)


def _params_for(defect: LabDefect, rng: random.Random) -> dict[str, object]:
    if defect.code == "LD-01":
        return {"unit_price_minor": rng.choice([125, 235, 995])}
    if defect.code == "LD-02":
        return {"minimum_quantity": 0}
    if defect.code == "LD-04":
        return {"boundary_price_minor": rng.choice([2000, 5000, 10000])}
    if defect.code == "LD-06":
        return {"validation_variant": rng.choice(["missing_tld", "plus_alias"])}
    if defect.code == "LD-09":
        return {"neighbor_offset": 1}
    if defect.code in {
        "LD-03",
        "LD-05",
        "LD-07",
        "LD-08",
        "LD-10",
        "LD-11",
        "LD-12",
        "LD-13",
        "LD-14",
        "LD-15",
        "PRACTICE-1",
        "PRACTICE-2",
        "PRACTICE-3",
    }:
        return {}
    raise ValueError("Unsupported defect")


@transaction.atomic
def create_session(
    *, user_id: uuid.UUID, template_id: uuid.UUID, idempotency_key: uuid.UUID
) -> tuple[LabSession, str]:
    if not lock_active_user(user_id):
        raise PermissionDenied()
    request_hash = hashlib.sha256(f"{user_id}:{template_id}".encode()).hexdigest()
    existing = LabSession.objects.filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        if existing.request_hash != request_hash or existing.user_id != user_id:
            raise IdempotencyMismatchError
        return existing, _signed_launch_token(existing.id)
    template = LabTemplate.objects.get(id=template_id, is_training=True)
    version = template.versions.filter(is_published=True).first()
    if version is None:
        raise LabTemplate.DoesNotExist
    from contexts.labs.unlocks import effective_rule, entitlement_for

    rule = effective_rule(version.unlock_rule, version.difficulty, version.skill_slug)
    if not entitlement_for(user_id, [rule]).allows(rule):
        raise LabLockedError
    active_states = [
        LabSession.State.PROVISIONING,
        LabSession.State.RUNNING,
        LabSession.State.PAUSED,
    ]
    if (
        LabSession.objects.filter(user_id=user_id, state__in=active_states).count()
        >= settings.LAB_ACTIVE_SESSION_LIMIT
    ):
        raise QuotaExceededError
    seed = _seed_for(user_id, version.id, idempotency_key)
    launch_token = _signed_launch_token(uuid.uuid7())
    session_id = uuid.UUID(launch_token.split(".", 1)[0])
    now = timezone.now()
    launch_token = _signed_launch_token(session_id)
    session = LabSession.objects.create(
        id=session_id,
        user_id=user_id,
        template_version=version,
        seed=seed,
        ttl_expires_at=now + timedelta(seconds=version.session_ttl_seconds),
        launch_token_digest=_digest(launch_token),
        launch_token_expires_at=now + timedelta(seconds=settings.LAB_LAUNCH_TOKEN_TTL_SECONDS),
        idempotency_key=idempotency_key,
        request_hash=request_hash,
    )
    rng = random.Random(seed)
    defects = list(version.defects.order_by("code"))
    selected = rng.sample(defects, version.defect_selection_count)
    for position, defect in enumerate(selected, start=1):
        LabSessionDefect.objects.create(
            session=session,
            defect=defect,
            params=_params_for(defect, rng),
            position=position,
        )
    return session, launch_token


@transaction.atomic
def exchange_launch_token(raw_token: str) -> tuple[LabSession, str, list[dict[str, object]]]:
    try:
        session_id = uuid.UUID(raw_token.split(".", 1)[0])
    except (ValueError, IndexError) as exc:
        raise InvalidLabTokenError from exc
    try:
        session = LabSession.objects.select_for_update().get(id=session_id)
    except LabSession.DoesNotExist as exc:
        raise InvalidLabTokenError from exc
    now = timezone.now()
    if (
        not hmac.compare_digest(session.launch_token_digest, _digest(raw_token))
        or session.launch_token_used_at is not None
        or session.launch_token_expires_at <= now
        or session.ttl_expires_at <= now
        or session.state != LabSession.State.PROVISIONING
    ):
        raise InvalidLabTokenError
    access_token = secrets.token_urlsafe(32)
    session.launch_token_used_at = now
    session.access_token_digest = _digest(access_token)
    session.started_at = now
    session.state = LabSession.State.RUNNING
    session.save(
        update_fields=[
            "launch_token_used_at",
            "access_token_digest",
            "started_at",
            "state",
            "updated_at",
        ]
    )
    behaviors = [
        {"key": item.defect.behavior_key, "params": item.params}
        for item in session.defects.select_related("defect").order_by("position")
    ]
    return session, access_token, behaviors


def validate_access_token(*, session_id: uuid.UUID, raw_token: str) -> LabSession:
    try:
        session = LabSession.objects.get(id=session_id)
    except LabSession.DoesNotExist as exc:
        raise InvalidLabTokenError from exc
    if (
        not session.access_token_digest
        or not hmac.compare_digest(session.access_token_digest, _digest(raw_token))
        or session.state not in (LabSession.State.RUNNING, LabSession.State.PAUSED)
        or session.ttl_expires_at <= timezone.now()
    ):
        raise InvalidLabTokenError
    return session


@transaction.atomic
def reset_session(*, user_id: uuid.UUID, session_id: uuid.UUID) -> LabReset:
    session = LabSession.objects.select_for_update().get(id=session_id)
    if session.user_id != user_id:
        raise LabSession.DoesNotExist
    if session.state not in (LabSession.State.RUNNING, LabSession.State.PAUSED):
        raise InvalidTransitionError
    if session.reset_count >= session.template_version.reset_limit:
        raise ResetLimitError
    session.reset_count += 1
    session.save(update_fields=["reset_count", "updated_at"])
    return LabReset.objects.create(
        session=session,
        number=session.reset_count,
        requested_by_user_id=user_id,
    )


def _request_cleanup(session: LabSession, now: datetime) -> LabCleanupRequest:
    cleanup, created = LabCleanupRequest.objects.get_or_create(
        session=session,
        defaults={"deadline_at": now + timedelta(seconds=settings.LAB_CLEANUP_DEADLINE_SECONDS)},
    )
    if created:
        enqueue_event(
            kind="lab.cleanup_requested",
            aggregate_type="labs.cleanup_request",
            aggregate_id=cleanup.id,
        )
    return cleanup


@transaction.atomic
def finish_session(*, user_id: uuid.UUID, session_id: uuid.UUID) -> LabSession:
    session = LabSession.objects.select_for_update().get(id=session_id)
    if session.user_id != user_id:
        raise LabSession.DoesNotExist
    if session.state not in (
        LabSession.State.PROVISIONING,
        LabSession.State.RUNNING,
        LabSession.State.PAUSED,
    ):
        raise InvalidTransitionError
    now = timezone.now()
    session.state = LabSession.State.FINISHED
    session.finished_at = now
    session.save(update_fields=["state", "finished_at", "updated_at"])
    _request_cleanup(session, now)
    return session


@transaction.atomic
def expire_sessions(now: datetime | None = None) -> int:
    current = now or timezone.now()
    sessions = list(
        LabSession.objects.select_for_update().filter(
            state__in=[
                LabSession.State.PROVISIONING,
                LabSession.State.RUNNING,
                LabSession.State.PAUSED,
            ],
            ttl_expires_at__lte=current,
        )
    )
    for session in sessions:
        session.state = LabSession.State.EXPIRED
        session.finished_at = current
        session.save(update_fields=["state", "finished_at", "updated_at"])
        _request_cleanup(session, current)
    return len(sessions)


@transaction.atomic
def process_cleanup(cleanup_id: uuid.UUID, cleaner: RuntimeCleaner | None = None) -> None:
    cleanup_query = LabCleanupRequest.objects.select_for_update().select_related("session")
    cleanup = cleanup_query.get(id=cleanup_id)
    if cleanup.state == LabCleanupRequest.State.SUCCEEDED:
        return
    cleanup.state = LabCleanupRequest.State.RUNNING
    cleanup.attempts += 1
    cleanup.save(update_fields=["state", "attempts", "updated_at"])
    try:
        (cleaner or HttpRuntimeCleaner()).destroy(cleanup.session_id)
    except RuntimeError:
        cleanup.state = LabCleanupRequest.State.FAILED
        cleanup.last_error_code = "runtime_unreachable"
        cleanup.save(update_fields=["state", "last_error_code", "updated_at"])
        raise
    now = timezone.now()
    cleanup.state = LabCleanupRequest.State.SUCCEEDED
    cleanup.completed_at = now
    cleanup.last_error_code = ""
    cleanup.save(update_fields=["state", "completed_at", "last_error_code", "updated_at"])
    session = cleanup.session
    session.state = LabSession.State.DESTROYED
    session.destroyed_at = now
    session.access_token_digest = ""
    session.save(update_fields=["state", "destroyed_at", "access_token_digest", "updated_at"])


@transaction.atomic
def reconcile_cleanup(now: datetime | None = None) -> int:
    current = now or timezone.now()
    stale = list(overdue_cleanup_requests(current).select_related("session"))
    for cleanup in stale:
        LabSecurityAlert.objects.get_or_create(
            session=cleanup.session,
            kind="lab_cleanup_deadline_missed",
            defaults={"payload": {"cleanup_request_id": str(cleanup.id)}},
        )
        enqueue_event(
            kind="lab.cleanup_requested",
            aggregate_type="labs.cleanup_request",
            aggregate_id=cleanup.id,
        )
    return len(stale)


def canonical_trace(payload: dict[str, object]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def trace_signature(payload: dict[str, object]) -> str:
    return hmac.new(
        settings.LAB_TRACE_HMAC_KEY.encode(), canonical_trace(payload), hashlib.sha256
    ).hexdigest()


@transaction.atomic
def record_trace(payload: dict[str, object], signature: str) -> LabTraceEvent:
    required = {"version", "session_id", "seq", "kind", "timestamp", "nonce", "payload"}
    if set(payload) != required or not hmac.compare_digest(trace_signature(payload), signature):
        raise InvalidTraceError
    try:
        session_id = uuid.UUID(str(payload["session_id"]))
        raw_seq = payload["seq"]
        if not isinstance(raw_seq, int):
            raise InvalidTraceError
        seq = raw_seq
        emitted_at = datetime.fromisoformat(str(payload["timestamp"]).replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise InvalidTraceError from exc
    if abs((timezone.now() - emitted_at).total_seconds()) > settings.LAB_TRACE_CLOCK_SKEW_SECONDS:
        raise InvalidTraceError
    session = LabSession.objects.select_for_update().get(id=session_id)
    if session.state not in (LabSession.State.RUNNING, LabSession.State.PAUSED):
        raise InvalidTraceError
    if seq != session.last_trace_seq + 1:
        raise InvalidTraceError
    kind = str(payload["kind"])
    event_payload = payload["payload"]
    if kind != "behavior_triggered" or not isinstance(event_payload, dict):
        raise InvalidTraceError
    if set(event_payload) != {"behavior_key"}:
        raise InvalidTraceError
    selected = session.defects.filter(defect__behavior_key=event_payload["behavior_key"]).exists()
    if not selected:
        raise InvalidTraceError
    event = LabTraceEvent.objects.create(
        session=session,
        seq=seq,
        kind=kind,
        payload=event_payload,
        emitted_at=emitted_at,
        nonce=str(payload["nonce"]),
        signature=signature,
    )
    session.last_trace_seq = seq
    session.save(update_fields=["last_trace_seq", "updated_at"])
    return event


def get_owned_report_build(session_id: uuid.UUID, actor: uuid.UUID) -> str | None:
    session = (
        LabSession.objects.filter(id=session_id, user_id=actor)
        .select_related("template_version")
        .first()
    )
    return f"{session.template_version.build}-{session.seed}" if session else None


@transaction.atomic
def close_account_lab_sessions(user_id: uuid.UUID) -> None:
    active = (LabSession.State.PROVISIONING, LabSession.State.RUNNING, LabSession.State.PAUSED)
    sessions = LabSession.objects.select_for_update().filter(user_id=user_id, state__in=active)
    now = timezone.now()
    for session in sessions.order_by("pk"):
        session.state = LabSession.State.FINISHED
        session.finished_at = now
        session.save(update_fields=["state", "finished_at", "updated_at"])
        _request_cleanup(session, now)
