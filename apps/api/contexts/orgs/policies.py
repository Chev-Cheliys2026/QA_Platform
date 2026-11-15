import uuid

from contexts.orgs.models import Organization, OrgMembership


def can_invite(user_id: uuid.UUID, organization: Organization) -> bool:
    return OrgMembership.objects.filter(
        organization=organization,
        user_id=user_id,
        role=OrgMembership.Role.OWNER,
        active=True,
    ).exists()
