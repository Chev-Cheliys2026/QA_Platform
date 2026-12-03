import re
import unicodedata
import uuid
from datetime import datetime

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from contexts.identity.selectors import lock_active_user
from contexts.orgs.selectors import organization_exists
from contexts.profiles.models import (
    CandidateProfile,
    ProfileVisibility,
    VisibilityGrant,
    VisibilityGrantRevocation,
)
from contexts.profiles.policies import EMPLOYER_TASK_PURPOSE


def clean_profile_text(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    printable = "".join(character for character in normalized if character.isprintable())
    return re.sub(r"\s+", " ", printable).strip()


@transaction.atomic
def ensure_profile(user_id: uuid.UUID) -> CandidateProfile:
    profile, _ = CandidateProfile.objects.get_or_create(user_id=user_id)
    ProfileVisibility.objects.get_or_create(profile=profile)
    return profile


@transaction.atomic
def update_profile(
    *,
    user_id: uuid.UUID,
    display_name: str,
    city: str,
    goal: str,
    experience_years: int | None,
    work_formats: list[str],
    hours_per_week: int | None,
    open_to_offers: bool,
) -> CandidateProfile:
    if not lock_active_user(user_id):
        raise PermissionDenied()
    if goal and goal not in CandidateProfile.Goal.values:
        raise ValueError("Unsupported goal")
    if len(work_formats) != len(set(work_formats)) or any(
        value not in CandidateProfile.WorkFormat.values for value in work_formats
    ):
        raise ValueError("Unsupported work format")
    if experience_years is not None and not 0 <= experience_years <= 60:
        raise ValueError("Unsupported experience")
    if hours_per_week is not None and not 1 <= hours_per_week <= 80:
        raise ValueError("Unsupported weekly hours")
    profile = ensure_profile(user_id)
    profile.display_name = clean_profile_text(display_name)
    profile.city = clean_profile_text(city)
    profile.goal = goal
    profile.experience_years = experience_years
    profile.work_formats = work_formats
    profile.hours_per_week = hours_per_week
    profile.open_to_offers = open_to_offers
    profile.save()
    return profile


@transaction.atomic
def set_visibility(*, user_id: uuid.UUID, mode: str) -> ProfileVisibility:
    if not lock_active_user(user_id):
        raise PermissionDenied()
    if mode not in ProfileVisibility.Mode.values:
        raise ValueError("Unsupported visibility")
    profile = ensure_profile(user_id)
    visibility = ProfileVisibility.objects.select_for_update().get(profile=profile)
    if mode == ProfileVisibility.Mode.LINK and visibility.mode != mode:
        visibility.public_id = uuid.uuid7()
    visibility.mode = mode
    visibility.save(update_fields=["mode", "public_id", "updated_at"])
    return visibility


@transaction.atomic
def create_grant(
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    purpose: str,
    contact_access: bool,
    expires_at: datetime,
) -> VisibilityGrant:
    if not lock_active_user(user_id):
        raise PermissionDenied()
    if not organization_exists(organization_id):
        raise ValueError("Unknown organization")
    if expires_at <= timezone.now():
        raise ValueError("Grant must expire in the future")
    purpose = clean_profile_text(purpose)
    if purpose == EMPLOYER_TASK_PURPOSE and contact_access:
        raise ValueError("A task assignment grant does not share contact details")
    profile = ensure_profile(user_id)
    return VisibilityGrant.objects.create(
        profile=profile,
        organization_id=organization_id,
        purpose=purpose,
        contact_access=contact_access,
        expires_at=expires_at,
        created_by_user_id=user_id,
    )


@transaction.atomic
def revoke_grant(
    *, user_id: uuid.UUID, grant_id: uuid.UUID, reason: str
) -> VisibilityGrantRevocation:
    # Serialize task-grant revocation with assignment. Account closure may already hold this lock.
    lock_active_user(user_id)
    profile = ensure_profile(user_id)
    grant = VisibilityGrant.objects.select_for_update().get(id=grant_id, profile=profile)
    if VisibilityGrantRevocation.objects.filter(grant=grant).exists():
        raise ValueError("Grant is already revoked")
    return VisibilityGrantRevocation.objects.create(
        grant=grant,
        revoked_by_user_id=user_id,
        reason=clean_profile_text(reason),
    )


@transaction.atomic
def clear_closed_profile(user_id: uuid.UUID) -> None:
    profile = CandidateProfile.objects.select_for_update().filter(user_id=user_id).first()
    if profile is None:
        return
    ProfileVisibility.objects.filter(profile=profile).update(
        mode=ProfileVisibility.Mode.PRIVATE, public_id=uuid.uuid7(), updated_at=timezone.now()
    )
    grants = VisibilityGrant.objects.select_for_update().filter(profile=profile).order_by("pk")
    for grant in grants:
        VisibilityGrantRevocation.objects.get_or_create(
            grant=grant, defaults={"revoked_by_user_id": user_id, "reason": "account_closed"}
        )
    CandidateProfile.objects.filter(pk=profile.pk).update(
        display_name="",
        city="",
        goal="",
        experience_years=None,
        work_formats=[],
        hours_per_week=None,
        open_to_offers=False,
        updated_at=timezone.now(),
    )
