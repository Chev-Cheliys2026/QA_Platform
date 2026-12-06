from django.urls import path

from contexts.labs.api.views import (
    ActiveLabSessionsView,
    BookingCheckView,
    InternalLabLaunchView,
    InternalLabStateView,
    InternalLabTraceView,
    LabListView,
    LabSessionCreateView,
    LabSessionDetailView,
    LabSessionFinishView,
    LabSessionResetView,
)

urlpatterns = [
    path("me/lab-sessions/active", ActiveLabSessionsView.as_view(), name="lab-active"),
    path("labs", LabListView.as_view(), name="labs-list"),
    path("labs/<uuid:template_id>/sessions", LabSessionCreateView.as_view(), name="lab-start"),
    path("lab-sessions/<uuid:session_id>", LabSessionDetailView.as_view(), name="lab-session"),
    path(
        "lab-sessions/<uuid:session_id>/booking-check",
        BookingCheckView.as_view(),
        name="booking-check",
    ),
    path(
        "lab-sessions/<uuid:session_id>/reset",
        LabSessionResetView.as_view(),
        name="lab-reset",
    ),
    path(
        "lab-sessions/<uuid:session_id>/finish",
        LabSessionFinishView.as_view(),
        name="lab-finish",
    ),
    path("internal/lab-launch", InternalLabLaunchView.as_view(), name="internal-lab-launch"),
    path("internal/lab-trace", InternalLabTraceView.as_view(), name="internal-lab-trace"),
    path("internal/lab-state", InternalLabStateView.as_view(), name="internal-lab-state"),
]
