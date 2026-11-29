import uuid
from typing import Any

from django.db import transaction
from django.db.models import Case, Value, When
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.assessments.registry import rubric_versions, set_rubric_version
from contexts.audit.models import AuditEntry, Complaint
from contexts.audit.services import record
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.identity.selectors import is_active_staff, is_verified_user
from contexts.jobs.selectors import public_jobs
from contexts.labs.registry import lab_versions, set_lab_version
from contexts.orgs.selectors import verified_organizations
from platform_api.responses import privacy_headers


class StaffView(AuthenticatedView):
    def check_permissions(self, request: Request) -> None:
        super().check_permissions(request)
        if not is_active_staff(authenticated_user(request).id):
            raise PermissionDenied()


class ComplaintInput(serializers.Serializer[Any]):
    target_type = serializers.ChoiceField(choices=("job", "organization"))
    target_id = serializers.UUIDField()
    reason = serializers.SlugField(max_length=80)


class ComplaintSerializer(ComplaintInput):
    id = serializers.UUIDField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()


class ComplaintDecision(serializers.Serializer[Any]):
    status = serializers.ChoiceField(choices=("resolved", "dismissed"))
    reason = serializers.SlugField(max_length=80)


class SubmitComplaintView(AuthenticatedView):
    @extend_schema(request=ComplaintInput, responses={201: ComplaintSerializer})
    def post(self, request: Request) -> Response:
        actor = authenticated_user(request).id
        if not is_verified_user(actor):
            raise PermissionDenied()
        serializer = ComplaintInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        targets = public_jobs() if data["target_type"] == "job" else verified_organizations()
        if not targets.filter(pk=data["target_id"]).exists():
            raise NotFound()
        complaint, _ = Complaint.objects.get_or_create(
            reporter_id=actor,
            target_type=data["target_type"],
            target_id=data["target_id"],
            status=Complaint.Status.OPEN,
            defaults={"reason": data["reason"]},
        )
        return privacy_headers(Response(ComplaintSerializer(complaint).data, status=201))


class StaffComplaintView(StaffView):
    @extend_schema(responses=ComplaintSerializer(many=True))
    def get(self, request: Request) -> Response:
        complaints = Complaint.objects.order_by(
            Case(When(status=Complaint.Status.OPEN, then=Value(0)), default=Value(1)),
            "-id",
        )[:100]
        return privacy_headers(Response(ComplaintSerializer(complaints, many=True).data))


class StaffComplaintDecisionView(StaffView):
    @extend_schema(request=ComplaintDecision, responses={204: None})
    @transaction.atomic
    def put(self, request: Request, complaint_id: uuid.UUID) -> Response:
        serializer = ComplaintDecision(data=request.data)
        serializer.is_valid(raise_exception=True)
        complaint = Complaint.objects.select_for_update().filter(pk=complaint_id).first()
        if complaint is None:
            raise NotFound()
        status = serializer.validated_data["status"]
        if complaint.status == status:
            return Response(status=204)
        if complaint.status != Complaint.Status.OPEN:
            raise ValidationError("The complaint has already been closed.")
        complaint.status = status
        complaint.save(update_fields=["status"])
        record(
            authenticated_user(request).id,
            f"complaint_{status}",
            "complaint",
            complaint.id,
            serializer.validated_data["reason"],
        )
        return privacy_headers(Response(status=204))


class AuditEntrySerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    actor_id = serializers.UUIDField()
    action = serializers.CharField()
    target_type = serializers.CharField()
    target_id = serializers.CharField()
    reason = serializers.CharField()
    created_at = serializers.DateTimeField()


class StaffAuditView(StaffView):
    @extend_schema(responses=AuditEntrySerializer(many=True))
    def get(self, request: Request) -> Response:
        entries = AuditEntry.objects.order_by("-id")[:100]
        return privacy_headers(Response(AuditEntrySerializer(entries, many=True).data))


class LabRegistrySerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    template__slug = serializers.CharField()
    version = serializers.CharField()
    build = serializers.CharField()
    is_published = serializers.BooleanField()


class RubricRegistrySerializer(serializers.Serializer[Any]):
    code = serializers.CharField()
    weights = serializers.DictField(child=serializers.IntegerField())
    is_published = serializers.BooleanField()


class RegistrySerializer(serializers.Serializer[Any]):
    labs = LabRegistrySerializer(many=True)
    rubrics = RubricRegistrySerializer(many=True)


class PublishInput(serializers.Serializer[Any]):
    published = serializers.BooleanField()
    reason = serializers.SlugField(max_length=80)


class StaffRegistryView(StaffView):
    @extend_schema(responses=RegistrySerializer)
    def get(self, request: Request) -> Response:
        return privacy_headers(
            Response(
                RegistrySerializer({"labs": lab_versions(), "rubrics": rubric_versions()}).data
            )
        )


class StaffLabPublishView(StaffView):
    @extend_schema(request=PublishInput, responses={204: None})
    def put(self, request: Request, version_id: uuid.UUID) -> Response:
        serializer = PublishInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        set_lab_version(
            authenticated_user(request).id, version_id, data["published"], data["reason"]
        )
        return privacy_headers(Response(status=204))


class StaffRubricPublishView(StaffView):
    @extend_schema(request=PublishInput, responses={204: None})
    def put(self, request: Request, code: str) -> Response:
        serializer = PublishInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        set_rubric_version(authenticated_user(request).id, code, data["published"], data["reason"])
        return privacy_headers(Response(status=204))
