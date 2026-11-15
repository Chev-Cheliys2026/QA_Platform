from django.urls import path
from drf_spectacular.views import SpectacularAPIView

from platform_api.views import HealthView, ReadinessView

urlpatterns = [
    path("api/v1/health", HealthView.as_view(), name="health"),
    path("api/v1/readiness", ReadinessView.as_view(), name="readiness"),
    path("api/v1/schema", SpectacularAPIView.as_view(), name="schema"),
]
