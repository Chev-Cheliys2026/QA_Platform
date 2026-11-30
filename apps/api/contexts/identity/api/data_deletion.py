from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.identity.models import DataDeletionRequest
from contexts.identity.services import request_data_deletion
from platform_api.responses import privacy_headers


class DataDeletionStatusSerializer(serializers.Serializer[dict[str, object]]):
    status = serializers.ChoiceField(choices=("none", "pending"))
    requested_at = serializers.DateTimeField(allow_null=True)


def payload(record: DataDeletionRequest | None) -> dict[str, object]:
    return {
        "status": "pending" if record else "none",
        "requested_at": record.requested_at if record else None,
    }


class MyDataDeletionView(AuthenticatedView):
    @extend_schema(responses=DataDeletionStatusSerializer)
    def get(self, request: Request) -> Response:
        owner = authenticated_user(request)
        record = DataDeletionRequest.objects.filter(user=owner).first()
        return privacy_headers(Response(payload(record)))

    @extend_schema(
        request=None,
        responses={200: DataDeletionStatusSerializer, 201: DataDeletionStatusSerializer},
    )
    def post(self, request: Request) -> Response:
        record, created = request_data_deletion(authenticated_user(request))
        return privacy_headers(Response(payload(record), status=201 if created else 200))
