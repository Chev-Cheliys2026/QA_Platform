from django.urls import path

from contexts.evidence.api import views

urlpatterns = [
    path(
        "admin/orgs/<uuid:organization_id>/evidence/revoke",
        views.RevokeOrganizationEvidenceView.as_view(),
    ),
    path("verify/<uuid:evidence_id>", views.VerifyView.as_view()),
    path("me/evidence/<uuid:evidence_id>/source", views.EvidenceSourceView.as_view()),
    path("me/evidence/<uuid:evidence_id>/visibility", views.VisibilityView.as_view()),
    path("admin/evidence/<uuid:evidence_id>/revoke", views.RevokeView.as_view()),
]
