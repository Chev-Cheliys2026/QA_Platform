import uuid

from django.db.models import QuerySet

from contexts.profiles.models import CandidateProfile, VisibilityGrant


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
