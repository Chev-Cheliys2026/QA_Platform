import uuid
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.jobs.contacts import decide_contact, request_contact
from platform_api.responses import privacy_headers


class ContactDecisionInput(serializers.Serializer[Any]):
    decision = serializers.ChoiceField(choices=("approved", "declined", "revoked"))


class ApplicationContactView(AuthenticatedView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, application_id: uuid.UUID) -> Response:
        request_contact(authenticated_user(request).id, application_id)
        return privacy_headers(Response(status=204))

    @extend_schema(request=ContactDecisionInput, responses={204: None})
    def put(self, request: Request, application_id: uuid.UUID) -> Response:
        serializer = ContactDecisionInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        decide_contact(
            authenticated_user(request).id, application_id, serializer.validated_data["decision"]
        )
        return privacy_headers(Response(status=204))
