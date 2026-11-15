import uuid
from dataclasses import dataclass

from contexts.identity.models import ActionToken, Identity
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


def get_action_email(token_id: uuid.UUID) -> ActionEmail:
    token = ActionToken.objects.select_related("user__identity").get(id=token_id)
    raw, digest = create_link_token(token.id, token.purpose)
    if digest != token.token_digest:
        raise ValueError("Token digest mismatch")
    return ActionEmail(
        purpose=token.purpose,
        raw_token=raw,
        recipient=token.user.identity.email_normalized,
        locale=token.user.locale,
    )
