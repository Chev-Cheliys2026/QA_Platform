import uuid

from django.db.models import Q
from django.utils import timezone

from contexts.orgs.selectors import active_organization_ids, verified_organization_ids
from contexts.profiles.models import CandidateProfile, ProfileVisibility, VisibilityGrant

APPLICATION_CONTACT_PURPOSE = "application_contact_request"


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
    if profile.visibility.mode != ProfileVisibility.Mode.EMPLOYERS:
        grants = grants.filter(
            ~Q(purpose=APPLICATION_CONTACT_PURPOSE)
            | Q(organization_id__in=verified_organization_ids(viewer_user_id))
        )
    return [grant for grant in grants if not hasattr(grant, "revocation")]


def can_view_profile(profile: CandidateProfile, viewer_user_id: uuid.UUID | None) -> bool:
    if viewer_user_id == profile.user_id:
        return True
    mode = profile.visibility.mode
    if mode == ProfileVisibility.Mode.EMPLOYERS:
        return viewer_user_id is not None and bool(verified_organization_ids(viewer_user_id))
    if any(
        grant.purpose != APPLICATION_CONTACT_PURPOSE
        for grant in _active_grants(profile, viewer_user_id)
    ):
        return True
    return mode in (ProfileVisibility.Mode.LINK, ProfileVisibility.Mode.PUBLIC)


def can_view_contacts(profile: CandidateProfile, viewer_user_id: uuid.UUID | None) -> bool:
    if viewer_user_id == profile.user_id:
        return True
    return any(grant.contact_access for grant in _active_grants(profile, viewer_user_id))


def grant_is_revoked(grant: VisibilityGrant) -> bool:
    return hasattr(grant, "revocation")
