import uuid

from django.utils import timezone

from contexts.orgs.selectors import active_organization_ids, verified_organization_ids
from contexts.profiles.models import CandidateProfile, ProfileVisibility, VisibilityGrant

APPLICATION_CONTACT_PURPOSE = "application_contact_request"
EMPLOYER_TASK_PURPOSE = "employer_task_assignment"
SCOPED_PURPOSES = {APPLICATION_CONTACT_PURPOSE, EMPLOYER_TASK_PURPOSE}


def _active_grants(
    profile: CandidateProfile, viewer_user_id: uuid.UUID | None
) -> list[VisibilityGrant]:
    if viewer_user_id is None:
        return []
    organization_ids = (
        verified_organization_ids(viewer_user_id)
        if profile.visibility.mode == ProfileVisibility.Mode.EMPLOYERS
        else active_organization_ids(viewer_user_id)
    )
    if not organization_ids:
        return []
    grants = profile.visibility_grants.filter(
        organization_id__in=organization_ids,
        expires_at__gt=timezone.now(),
    ).select_related("revocation")
    return [grant for grant in grants if not hasattr(grant, "revocation")]


def can_view_profile(profile: CandidateProfile, viewer_user_id: uuid.UUID | None) -> bool:
    if viewer_user_id == profile.user_id:
        return True
    mode = profile.visibility.mode
    if mode == ProfileVisibility.Mode.EMPLOYERS:
        return viewer_user_id is not None and bool(verified_organization_ids(viewer_user_id))
    if any(
        grant.purpose not in SCOPED_PURPOSES for grant in _active_grants(profile, viewer_user_id)
    ):
        return True
    return mode in (ProfileVisibility.Mode.LINK, ProfileVisibility.Mode.PUBLIC)


def can_view_contacts(profile: CandidateProfile, viewer_user_id: uuid.UUID | None) -> bool:
    if viewer_user_id == profile.user_id:
        return True
    return any(
        grant.contact_access and grant.purpose not in SCOPED_PURPOSES
        for grant in _active_grants(profile, viewer_user_id)
    )


def grant_is_revoked(grant: VisibilityGrant) -> bool:
    return hasattr(grant, "revocation")
