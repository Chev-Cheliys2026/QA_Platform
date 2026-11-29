import uuid

from contexts.orgs.models import Organization, OrgMembership


def active_organization_ids(user_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        OrgMembership.objects.filter(user_id=user_id, active=True).values_list(
            "organization_id", flat=True
        )
    )


def verified_organization_ids(user_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        OrgMembership.objects.filter(
            user_id=user_id, active=True, organization__is_verified=True
        ).values_list("organization_id", flat=True)
    )


def organization_exists(organization_id: uuid.UUID) -> bool:
    return Organization.objects.filter(id=organization_id).exists()
