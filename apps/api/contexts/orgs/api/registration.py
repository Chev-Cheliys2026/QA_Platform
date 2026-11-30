import uuid
from typing import Any

from django.db.models import OuterRef, Prefetch, Subquery
from django.http import HttpResponse
from django.utils.http import content_disposition_header
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.audit.services import record
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.orgs.document_scan import scan_document
from contexts.orgs.models import Organization, OrganizationDocument, OrgVerificationDecision
from contexts.orgs.registration import (
    MAX_DOCUMENT_BYTES,
    add_document,
    register,
    registrations,
    remove_document,
    reviewed_registrations,
    submit_registration,
    update_registration,
)
from platform_api.responses import privacy_headers


class RegistrationInput(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=160)
    brand = serializers.CharField(max_length=160, default="", allow_blank=True)
    website = serializers.URLField(max_length=250, default="", allow_blank=True)
    city = serializers.CharField(max_length=100)
    industry = serializers.CharField(max_length=100)
    size = serializers.CharField(max_length=40)

    def validate_website(self, value: str) -> str:
        if value and not value.lower().startswith(("https://", "http://")):
            raise serializers.ValidationError("Use an HTTP or HTTPS address.")
        return value


class OrganizationDocumentSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    size = serializers.IntegerField()
    uploaded_at = serializers.DateTimeField()
    scan_status = serializers.ChoiceField(choices=OrganizationDocument.ScanStatus.values)


class OrganizationRegistrationSerializer(RegistrationInput):
    id = serializers.UUIDField()
    registration = serializers.ChoiceField(choices=Organization.Registration.values)
    is_verified = serializers.BooleanField()
    documents = OrganizationDocumentSerializer(many=True)
    last_decision_reason = serializers.CharField(allow_null=True, default=None, read_only=True)


class DocumentUpload(serializers.Serializer[Any]):
    file = serializers.FileField()


class OrganizationRegistrationView(AuthenticatedView):
    @extend_schema(responses=OrganizationRegistrationSerializer(many=True))
    def get(self, request: Request) -> Response:
        decision = OrgVerificationDecision.objects.filter(organization_id=OuterRef("pk")).order_by(
            "-created_at", "-id"
        )
        organizations = (
            registrations(authenticated_user(request).id)
            .annotate(last_decision_reason=Subquery(decision.values("reason")[:1]))
            .prefetch_related(
                Prefetch(
                    "documents",
                    queryset=OrganizationDocument.objects.defer("content").order_by(
                        "uploaded_at", "id"
                    ),
                )
            )
        )
        return privacy_headers(
            Response(OrganizationRegistrationSerializer(organizations, many=True).data)
        )

    @extend_schema(
        request=RegistrationInput,
        responses={201: OrganizationRegistrationSerializer},
        parameters=[
            OpenApiParameter("Idempotency-Key", uuid.UUID, OpenApiParameter.HEADER, required=True)
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = RegistrationInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            key = uuid.UUID(request.headers.get("Idempotency-Key", ""))
        except ValueError:
            raise ValidationError({"Idempotency-Key": "A UUID is required."}) from None
        organization = register(authenticated_user(request).id, key, serializer.validated_data)
        return privacy_headers(
            Response(OrganizationRegistrationSerializer(organization).data, status=201)
        )


class OrganizationRegistrationUpdateView(AuthenticatedView):
    @extend_schema(request=RegistrationInput, responses={204: None})
    def put(self, request: Request, organization_id: uuid.UUID) -> Response:
        serializer = RegistrationInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        update_registration(
            authenticated_user(request).id, organization_id, serializer.validated_data
        )
        return privacy_headers(Response(status=204))


class OrganizationRegistrationSubmitView(AuthenticatedView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request, organization_id: uuid.UUID) -> Response:
        submit_registration(authenticated_user(request).id, organization_id)
        return privacy_headers(Response(status=204))


class OrganizationDocumentUploadView(AuthenticatedView):
    parser_classes = [MultiPartParser]

    @extend_schema(
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {"file": {"type": "string", "format": "binary"}},
                "required": ["file"],
            }
        },
        responses={201: OrganizationDocumentSerializer},
    )
    def post(self, request: Request, organization_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        get_object_or_404(registrations(actor), pk=organization_id)
        serializer = DocumentUpload(data=request.data)
        serializer.is_valid(raise_exception=True)
        file = serializer.validated_data["file"]
        if file.size > MAX_DOCUMENT_BYTES:
            raise ValidationError({"file": "The file must be at most 2 MiB."})
        name = "".join(character for character in file.name if character.isprintable())
        document = add_document(
            actor, organization_id, name or "document", file.read(MAX_DOCUMENT_BYTES + 1)
        )
        scanned = scan_document(document.pk)
        return privacy_headers(Response(OrganizationDocumentSerializer(scanned).data, status=201))


class OrganizationDocumentView(AuthenticatedView):
    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(
        self, request: Request, organization_id: uuid.UUID, document_id: uuid.UUID
    ) -> HttpResponse:
        actor = authenticated_user(request).id
        organizations = registrations(actor) | reviewed_registrations(actor)
        document = get_object_or_404(
            OrganizationDocument.objects.filter(
                organization_id__in=organizations.values("id"),
                scan_status=OrganizationDocument.ScanStatus.CLEAN,
            ),
            pk=document_id,
            organization_id=organization_id,
        )
        if not registrations(actor).filter(pk=organization_id).exists():
            record(
                actor,
                "document_downloaded",
                "organization_document",
                document_id,
                "registration_review",
            )
        return HttpResponse(
            bytes(document.content),
            content_type="application/octet-stream",
            headers={
                "Content-Disposition": content_disposition_header(True, document.name)
                or "attachment",
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox",
                "X-Robots-Tag": "noindex, nofollow",
                "Vary": "Cookie",
            },
        )

    @extend_schema(responses={204: None})
    def delete(
        self, request: Request, organization_id: uuid.UUID, document_id: uuid.UUID
    ) -> Response:
        remove_document(authenticated_user(request).id, organization_id, document_id)
        return privacy_headers(Response(status=204))
