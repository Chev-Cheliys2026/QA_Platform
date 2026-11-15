from django.urls import path

from contexts.orgs.api.views import InvitationAcceptView, InvitationCreateView

urlpatterns = [
    path(
        "orgs/<uuid:organization_id>/invitations",
        InvitationCreateView.as_view(),
        name="org-invitation-create",
    ),
    path("org-invitations/accept", InvitationAcceptView.as_view(), name="org-invitation-accept"),
]
