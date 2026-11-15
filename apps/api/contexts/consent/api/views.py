from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from contexts.consent.api.serializers import (
    ConsentReceiptSerializer,
    ConsentWithdrawSerializer,
    LegalDocumentSerializer,
)
from contexts.consent.models import ConsentReceipt
from contexts.consent.selectors import list_active_documents, list_user_consents
from contexts.consent.services import withdraw_consent
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from platform_api.problems import problem


class LegalDocumentsView(APIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(responses={200: LegalDocumentSerializer(many=True)})
    def get(self, request: Request) -> Response:
        locale = request.query_params.get("locale", "uz-Latn-UZ")
        return Response(LegalDocumentSerializer(list_active_documents(locale), many=True).data)


class MyConsentsView(AuthenticatedView):
    @extend_schema(responses={200: ConsentReceiptSerializer(many=True)})
    def get(self, request: Request) -> Response:
        receipts = list_user_consents(authenticated_user(request).id)
        return Response(ConsentReceiptSerializer(receipts, many=True).data)


class ConsentWithdrawView(AuthenticatedView):
    @extend_schema(request=ConsentWithdrawSerializer, responses={200: ConsentReceiptSerializer})
    def post(self, request: Request) -> Response:
        serializer = ConsentWithdrawSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            withdrawal = withdraw_consent(
                user_id=authenticated_user(request).id,
                receipt_id=serializer.validated_data["receipt_id"],
            )
        except ValueError, ConsentReceipt.DoesNotExist:
            return problem(
                request, code="conflict", status_code=409, detail="Consent cannot be withdrawn."
            )
        return Response({"id": withdrawal.id, "status": "withdrawn"})
