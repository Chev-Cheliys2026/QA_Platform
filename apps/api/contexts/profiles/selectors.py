import uuid

from django.db.models import QuerySet
from django.utils import timezone

from contexts.identity.selectors import active_verified_user_ids
from contexts.profiles.models import CandidateProfile, ProfileVisibility, VisibilityGrant


def get_profile_for_user(user_id: uuid.UUID) -> CandidateProfile:
    return CandidateProfile.objects.select_related("visibility").get(user_id=user_id)


def get_profile_by_public_id(public_id: uuid.UUID) -> CandidateProfile:
    return CandidateProfile.objects.select_related("visibility").get(
        visibility__public_id=public_id
    )


def find_profile_by_public_id(public_id: uuid.UUID) -> CandidateProfile | None:
    return (
        CandidateProfile.objects.select_related("visibility")
        .filter(visibility__public_id=public_id)
        .first()
    )


def list_profile_grants(profile: CandidateProfile) -> QuerySet[VisibilityGrant]:
    return profile.visibility_grants.select_related("revocation").order_by("-created_at")


def application_profile_snapshot(user_id: uuid.UUID) -> dict[str, object]:
    data = (
        CandidateProfile.objects.filter(user_id=user_id)
        .values("display_name", "city", "experience_years", "work_formats")
        .first()
    )
    return dict(data) if data is not None else {}


def employer_discoverable_profiles() -> QuerySet[CandidateProfile]:
    return CandidateProfile.objects.filter(
        visibility__mode=ProfileVisibility.Mode.EMPLOYERS, user_id__in=active_verified_user_ids()
    )


def contact_grant_is_active(grant_id: uuid.UUID) -> bool:
    return VisibilityGrant.objects.filter(
        pk=grant_id, contact_access=True, expires_at__gt=timezone.now(), revocation__isnull=True
    ).exists()


def export_data(user_id: uuid.UUID) -> dict[str, object]:
    from contexts.profiles.models import CandidateProfile, ProfileVisibility, VisibilityGrant

    return {
        "profile": list(
            CandidateProfile.objects.filter(user_id=user_id)
            .order_by("pk")
            .values(
                "id",
                "display_name",
                "city",
                "goal",
                "experience_years",
                "work_formats",
                "hours_per_week",
                "open_to_offers",
                "created_at",
                "updated_at",
            )
        ),
        "visibility": list(
            ProfileVisibility.objects.filter(profile__user_id=user_id)
            .order_by("pk")
            .values("mode", "public_id", "updated_at")
        ),
        "visibility_grants": list(
            VisibilityGrant.objects.filter(profile__user_id=user_id)
            .order_by("pk")
            .values(
                "id",
                "organization_id",
                "purpose",
                "contact_access",
                "expires_at",
                "created_at",
                "revocation__revoked_at",
            )
        ),
    }


def has_task_assignment_grant(candidate_id: uuid.UUID, organization_id: uuid.UUID) -> bool:
    return VisibilityGrant.objects.filter(
        profile__user_id=candidate_id,
        organization_id=organization_id,
        purpose="employer_task_assignment",
        expires_at__gt=timezone.now(),
        revocation__isnull=True,
    ).exists()
