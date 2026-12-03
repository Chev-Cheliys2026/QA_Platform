import uuid
from dataclasses import dataclass

from django.db.models import QuerySet

from contexts.identity.models import ActionToken, Identity, StaffAssignment, User
from contexts.identity.security import create_link_token


@dataclass(frozen=True)
class ActionEmail:
    purpose: str
    raw_token: str
    recipient: str
    locale: str


def get_identity_by_user_id(user_id: uuid.UUID) -> Identity:
    return Identity.objects.select_related("user").get(user_id=user_id)


def get_user_email_and_locale(user_id: uuid.UUID) -> tuple[str, str]:
    identity = get_identity_by_user_id(user_id)
    return identity.email_normalized, identity.user.locale


def get_action_email(token_id: uuid.UUID) -> ActionEmail | None:
    token = ActionToken.objects.select_related("user__identity").get(id=token_id)
    if not token.user.is_active:
        return None
    raw, digest = create_link_token(token.id, token.purpose)
    if digest != token.token_digest:
        raise ValueError("Token digest mismatch")
    return ActionEmail(
        purpose=token.purpose,
        raw_token=raw,
        recipient=token.user.identity.email_normalized,
        locale=token.user.locale,
    )


def lock_active_user(user_id: uuid.UUID) -> bool:
    return User.objects.select_for_update().filter(id=user_id, is_active=True).exists()


def is_active_staff(user_id: uuid.UUID) -> bool:
    return StaffAssignment.objects.filter(
        user_id=user_id, active=True, user__is_active=True
    ).exists()


def is_verified_user(user_id: uuid.UUID) -> bool:
    return Identity.objects.filter(
        user_id=user_id, user__is_active=True, verified_at__isnull=False
    ).exists()


def verified_team_emails(user_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    return dict(
        Identity.objects.filter(
            user_id__in=user_ids, verified_at__isnull=False, user__is_active=True
        ).values_list("user_id", "email_normalized")
    )


def verified_email_and_locale(user_id: uuid.UUID) -> tuple[str, str] | None:
    identity = (
        Identity.objects.select_related("user")
        .filter(user_id=user_id, user__is_active=True, verified_at__isnull=False)
        .first()
    )
    if identity is None:
        return None
    return identity.email_normalized, identity.user.locale


def export_data(user_id: uuid.UUID) -> dict[str, object]:
    from contexts.identity.models import DataDeletionRequest

    return {
        "deletion_request": DataDeletionRequest.objects.filter(user_id=user_id)
        .values("requested_at")
        .first(),
        "account": list(
            User.objects.filter(id=user_id)
            .order_by("pk")
            .values(
                "id",
                "locale",
                "created_at",
                "updated_at",
                "identity__email_normalized",
                "identity__verified_at",
            )
        ),
    }


def deletion_request_owner(request_id: uuid.UUID) -> uuid.UUID | None:
    from contexts.identity.models import DataDeletionRequest

    return (
        DataDeletionRequest.objects.filter(pk=request_id).values_list("user_id", flat=True).first()
    )


def active_verified_user_ids() -> QuerySet[Identity, uuid.UUID]:
    return Identity.objects.filter(user__is_active=True, verified_at__isnull=False).values_list(
        "user_id", flat=True
    )
