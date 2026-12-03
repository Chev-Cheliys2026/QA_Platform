from __future__ import annotations

import uuid

from django.db.models import QuerySet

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


def owned_organization_ids(user_id: uuid.UUID) -> QuerySet[OrgMembership, uuid.UUID]:
    return OrgMembership.objects.filter(
        user_id=user_id, active=True, role=OrgMembership.Role.OWNER
    ).values_list("organization_id", flat=True)


def verified_organizations() -> QuerySet[Organization, uuid.UUID]:
    return Organization.objects.filter(is_verified=True).values_list("id", flat=True)


def job_organizations(user_id: uuid.UUID) -> QuerySet[Organization]:
    return Organization.objects.filter(id__in=owned_organization_ids(user_id)).order_by(
        "name", "id"
    )


def member_organization_ids(user_id: uuid.UUID) -> QuerySet[OrgMembership, uuid.UUID]:
    return OrgMembership.objects.filter(
        user_id=user_id,
        active=True,
        role=OrgMembership.Role.MEMBER,
    ).values_list("organization_id", flat=True)


def active_job_team_ids(organization_id: uuid.UUID) -> QuerySet[OrgMembership, uuid.UUID]:
    return (
        OrgMembership.objects.filter(
            organization_id=organization_id,
            active=True,
            role=OrgMembership.Role.MEMBER,
        )
        .order_by("user_id")
        .values_list("user_id", flat=True)
    )


def organization_name(organization_id: uuid.UUID) -> str:
    return Organization.objects.values_list("name", flat=True).get(pk=organization_id)


def organization_owner_ids(organization_id: uuid.UUID) -> QuerySet[OrgMembership, uuid.UUID]:
    return OrgMembership.objects.filter(
        organization_id=organization_id, role=OrgMembership.Role.OWNER, active=True
    ).values_list("user_id", flat=True)
