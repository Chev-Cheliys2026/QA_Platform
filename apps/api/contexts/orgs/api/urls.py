from django.urls import path

from contexts.orgs.api.views import (
    AdminOrganizationListView,
    InvitationAcceptView,
    InvitationCreateView,
    OrganizationVerificationView,
)

urlpatterns = [
    path("admin/orgs", AdminOrganizationListView.as_view(), name="admin-org-list"),
    path(
        "admin/orgs/<uuid:organization_id>/verification",
        OrganizationVerificationView.as_view(),
        name="organization-verification",
    ),
    path(
        "orgs/<uuid:organization_id>/invitations",
        InvitationCreateView.as_view(),
        name="org-invitation-create",
    ),
    path("org-invitations/accept", InvitationAcceptView.as_view(), name="org-invitation-accept"),
]
