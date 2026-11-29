from django.urls import path

from contexts.audit.api.views import (
    StaffAuditView,
    StaffComplaintDecisionView,
    StaffComplaintView,
    StaffLabPublishView,
    StaffRegistryView,
    StaffRubricPublishView,
    SubmitComplaintView,
)

urlpatterns = [
    path("complaints", SubmitComplaintView.as_view(), name="complaint-submit"),
    path("admin/complaints", StaffComplaintView.as_view(), name="staff-complaints"),
    path(
        "admin/complaints/<uuid:complaint_id>",
        StaffComplaintDecisionView.as_view(),
        name="staff-complaint-decision",
    ),
    path("admin/audit", StaffAuditView.as_view(), name="staff-audit"),
    path("admin/registry", StaffRegistryView.as_view(), name="staff-registry"),
    path(
        "admin/registry/labs/<uuid:version_id>",
        StaffLabPublishView.as_view(),
        name="staff-lab-publish",
    ),
    path(
        "admin/registry/rubrics/<slug:code>",
        StaffRubricPublishView.as_view(),
        name="staff-rubric-publish",
    ),
]
