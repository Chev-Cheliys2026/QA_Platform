from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.notifications.services import notification_preferences, set_notification_preferences
from platform_api.responses import privacy_headers


class NotificationPreferenceSerializer(serializers.Serializer[dict[str, bool]]):
    assessment_results = serializers.BooleanField(required=True)
    application_updates = serializers.BooleanField(required=True)
    contact_requests = serializers.BooleanField(required=True)


class NotificationPreferencesView(AuthenticatedView):
    @extend_schema(responses=NotificationPreferenceSerializer)
    def get(self, request: Request) -> Response:
        return privacy_headers(Response(notification_preferences(authenticated_user(request).id)))

    @extend_schema(
        request=NotificationPreferenceSerializer, responses=NotificationPreferenceSerializer
    )
    def put(self, request: Request) -> Response:
        serializer = NotificationPreferenceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = set_notification_preferences(
            authenticated_user(request).id, serializer.validated_data
        )
        return privacy_headers(Response(values))
