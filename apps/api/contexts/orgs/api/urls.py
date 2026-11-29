from django.urls import path

from contexts.orgs.api.registration import (
    OrganizationDocumentUploadView,
    OrganizationDocumentView,
    OrganizationRegistrationSubmitView,
    OrganizationRegistrationUpdateView,
    OrganizationRegistrationView,
)
from contexts.orgs.api.views import (
    AdminOrganizationListView,
    InvitationAcceptView,
    InvitationCreateView,
    OrganizationVerificationView,
)

urlpatterns = [
    path("me/organizations", OrganizationRegistrationView.as_view(), name="org-registration"),
    path(
        "me/organizations/<uuid:organization_id>",
        OrganizationRegistrationUpdateView.as_view(),
        name="org-registration-edit",
    ),
    path(
        "me/organizations/<uuid:organization_id>/submit",
        OrganizationRegistrationSubmitView.as_view(),
        name="org-registration-submit",
    ),
    path(
        "orgs/<uuid:organization_id>/documents",
        OrganizationDocumentUploadView.as_view(),
        name="org-document-upload",
    ),
    path(
        "orgs/<uuid:organization_id>/documents/<uuid:document_id>",
        OrganizationDocumentView.as_view(),
        name="org-document",
    ),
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
