from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from contexts.identity.api.data_deletion import MyDataDeletionView
from contexts.notifications.api.views import NotificationPreferencesView
from platform_api.data_export import MyDataExportView
from platform_api.learning import MyLearningPointsView, MyLearningProgressView
from platform_api.trainer import MyTrainerAnswerView, MyTrainerAttemptsView
from platform_api.views import HealthView, ReadinessView

urlpatterns = [
    path("api/v1/me/trainer-attempts", MyTrainerAttemptsView.as_view(), name="my-trainer-attempts"),
    path(
        "api/v1/me/trainer-attempts/<uuid:attempt_id>/answer",
        MyTrainerAnswerView.as_view(),
        name="my-trainer-answer",
    ),
    path("api/v1/auth/", include("contexts.identity.api.urls")),
    path("api/v1/", include("contexts.consent.api.urls")),
    path("api/v1/", include("contexts.orgs.api.urls")),
    path("api/v1/", include("contexts.jobs.api.urls")),
    path("api/v1/", include("contexts.profiles.api.urls")),
    path("api/v1/", include("contexts.skills.api.urls")),
    path("api/v1/", include("contexts.labs.api.urls")),
    path("api/v1/", include("contexts.assessments.api.urls")),
    path("api/v1/", include("contexts.evidence.api.urls")),
    path("api/v1/", include("contexts.audit.api.urls")),
    path(
        "api/v1/me/notification-preferences",
        NotificationPreferencesView.as_view(),
        name="my-notification-preferences",
    ),
    path(
        "api/v1/me/learning-progress", MyLearningProgressView.as_view(), name="my-learning-progress"
    ),
    path("api/v1/me/learning-points", MyLearningPointsView.as_view(), name="my-learning-points"),
    path("api/v1/me/data-export", MyDataExportView.as_view(), name="my-data-export"),
    path("api/v1/me/data-deletion", MyDataDeletionView.as_view(), name="my-data-deletion"),
    path("api/v1/health", HealthView.as_view(), name="health"),
    path("api/v1/readiness", ReadinessView.as_view(), name="readiness"),
    path("api/v1/schema", SpectacularAPIView.as_view(), name="schema"),
]
