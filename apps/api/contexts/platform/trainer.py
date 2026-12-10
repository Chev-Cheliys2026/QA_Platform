import hashlib
import uuid
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from contexts.identity.selectors import lock_active_user
from contexts.platform.models import TrainerAttempt


@dataclass(frozen=True)
class Variant:
    options: tuple[str, ...]
    accepted: frozenset[str]


VERSIONS: dict[tuple[str, int], tuple[Variant, ...]] = {
    ("class-pass", 1): (
        Variant(("location", "cutoff", "last-minute"), frozenset({"cutoff", "last-minute"})),
        Variant(("last-minute", "wording", "cutoff"), frozenset({"cutoff", "last-minute"})),
    ),
    ("library-seat", 1): (
        Variant(
            ("seat-window", "decoration", "seat-limit"), frozenset({"seat-window", "seat-limit"})
        ),
        Variant(
            ("reminder", "seat-limit", "seat-window"), frozenset({"seat-window", "seat-limit"})
        ),
    ),
}
SCENARIOS = ("class-pass", "library-seat")


class TrainerConflict(Exception):
    pass


class TrainerChoiceInvalid(Exception):
    pass


def definition(attempt: TrainerAttempt) -> Variant:
    return VERSIONS[attempt.scenario, attempt.version][attempt.variant]


@transaction.atomic
def start_attempt(user_id: uuid.UUID, scenario: str, request_key: uuid.UUID) -> TrainerAttempt:
    if not lock_active_user(user_id):
        raise PermissionDenied()
    existing = TrainerAttempt.objects.filter(user_id=user_id, request_key=request_key).first()
    if existing is not None:
        if existing.scenario != scenario:
            raise TrainerConflict()
        return existing

    attempt_id = uuid.uuid4()
    version = 1
    seed = hashlib.sha256(f"{attempt_id}:{scenario}:{version}".encode()).digest()
    variant = int.from_bytes(seed, "big") % len(VERSIONS[scenario, version])
    return TrainerAttempt.objects.create(
        id=attempt_id,
        user_id=user_id,
        request_key=request_key,
        scenario=scenario,
        version=version,
        variant=variant,
    )


@transaction.atomic
def answer_attempt(user_id: uuid.UUID, attempt_id: uuid.UUID, choice: str) -> TrainerAttempt:
    if not lock_active_user(user_id):
        raise PermissionDenied()
    attempt = TrainerAttempt.objects.filter(user_id=user_id, pk=attempt_id).first()
    if attempt is None:
        raise NotFound()
    if attempt.answered_at is not None:
        if attempt.choice != choice:
            raise TrainerConflict()
        return attempt

    variant = definition(attempt)
    if choice not in variant.options:
        raise TrainerChoiceInvalid()
    attempt.choice = choice
    attempt.accepted = choice in variant.accepted
    attempt.answered_at = timezone.now()
    attempt.save(update_fields=["choice", "accepted", "answered_at"])
    return attempt
