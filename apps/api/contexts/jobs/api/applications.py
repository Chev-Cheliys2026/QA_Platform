import uuid
from typing import Any

from django.core.exceptions import ObjectDoesNotExist
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.evidence.selectors import application_evidence_context
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.identity.selectors import active_verified_user_ids, get_user_email_and_locale
from contexts.jobs.access import MANAGE_ROLES, company_applications
from contexts.jobs.applications import NEXT, TERMINAL, apply, change_status
from contexts.jobs.models import Application, ContactRequest, JobAccess, JobChange
from contexts.matching.services import coverage
from contexts.profiles.selectors import contact_grant_is_active
from platform_api.responses import privacy_headers


class ApplicationInput(serializers.Serializer[Any]):
    cover_letter = serializers.CharField(max_length=4000, allow_blank=True, default="")
    share_profile = serializers.BooleanField()

    def validate_share_profile(self, value: bool) -> bool:
        if value is not True:
            raise serializers.ValidationError("Explicit profile sharing consent is required.")
        return value


class ApplicationReceipt(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=[Application.Status.SUBMITTED])


class StatusInput(serializers.Serializer[Any]):
    version = serializers.IntegerField(min_value=1)
    status = serializers.ChoiceField(choices=Application.Status.values)


class ApplicationEventSerializer(serializers.Serializer[Any]):
    status = serializers.ChoiceField(choices=Application.Status.values)
    created_at = serializers.DateTimeField()
    version = serializers.IntegerField()


class ApplicationSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    job_id = serializers.UUIDField()
    job_title = serializers.CharField()
    job_revision = serializers.IntegerField()
    status = serializers.ChoiceField(choices=Application.Status.values)
    version = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    allowed_statuses = serializers.ListField(child=serializers.CharField())
    history = ApplicationEventSerializer(many=True)
    cover_letter = serializers.CharField(allow_blank=True)
    profile_snapshot = serializers.DictField()
    evidence_snapshot = serializers.ListField(child=serializers.DictField())
    evidence_context = serializers.DictField(child=serializers.DictField())
    relevance = serializers.DictField(allow_null=True)
    contact_status = serializers.CharField(allow_null=True)
    contact_email = serializers.EmailField(allow_null=True)
    can_request_contact = serializers.BooleanField()
    can_compare = serializers.BooleanField()


def hides_candidate_details(application: Application, role: str) -> bool:
    return application.status == Application.Status.WITHDRAWN or role == JobAccess.Role.OBSERVER


def application_response(
    application: Application,
    *,
    candidate: bool,
    candidate_active: bool = False,
    job_content: dict[str, Any] | None = None,
    company_role: str = "",
    evidence_context: dict[str, dict[str, object]] | None = None,
) -> dict[str, Any]:
    status = Application.Status(application.status)
    allowed = []
    can_manage = company_role in MANAGE_ROLES
    if status not in TERMINAL and (candidate or can_manage):
        allowed = (
            [Application.Status.WITHDRAWN]
            if candidate
            else [NEXT[status], Application.Status.REJECTED]
        )
    hidden = not candidate and hides_candidate_details(application, company_role)
    current = evidence_context or {}
    can_compare = not candidate and not hidden and candidate_active and job_content is not None
    try:
        contact = application.contact_request
    except ObjectDoesNotExist:
        contact = None
    contact_status = contact.decision if contact else None
    email = None
    if contact and contact.decision == ContactRequest.Decision.APPROVED:
        if contact.grant_id is None or not contact_grant_is_active(contact.grant_id):
            contact_status = "inactive"
        elif can_manage and not hidden:
            email, _ = get_user_email_and_locale(application.candidate_id)
    return {
        "id": application.id,
        "job_id": application.job_id,
        "job_title": application.job_title,
        "job_revision": application.job_revision,
        "status": status,
        "version": application.version,
        "created_at": application.created_at,
        "allowed_statuses": allowed,
        "history": sorted(application.events.all(), key=lambda event: event.version),
        "cover_letter": "" if hidden else application.cover_letter,
        "profile_snapshot": {} if hidden else application.profile_snapshot,
        "evidence_snapshot": [] if hidden else application.evidence_snapshot,
        "evidence_context": {}
        if hidden
        else {
            entry["id"]: current[entry["id"]]
            for entry in application.evidence_snapshot
            if entry["id"] in current
        },
        "relevance": None
        if hidden or job_content is None
        else {
            **coverage(
                job_content["required_skills"],
                application.evidence_snapshot,
                job_content.get("required_skill_levels"),
            ),
            "required_levels": job_content.get("required_skill_levels") or {},
        },
        "contact_status": None if company_role == JobAccess.Role.OBSERVER else contact_status,
        "contact_email": email,
        "can_request_contact": can_manage and not hidden and contact is None,
        "can_compare": can_compare,
    }


class ApplyView(AuthenticatedView):
    @extend_schema(
        request=ApplicationInput,
        responses={201: ApplicationReceipt},
        parameters=[
            OpenApiParameter("Idempotency-Key", uuid.UUID, OpenApiParameter.HEADER, required=True)
        ],
    )
    def post(self, request: Request, job_id: uuid.UUID) -> Response:
        serializer = ApplicationInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            key = uuid.UUID(request.headers.get("Idempotency-Key", ""))
        except ValueError:
            raise ValidationError({"Idempotency-Key": "A UUID is required."}) from None
        application = apply(
            authenticated_user(request).id, job_id, key, serializer.validated_data["cover_letter"]
        )
        return privacy_headers(
            Response({"id": application.id, "status": Application.Status.SUBMITTED}, status=201)
        )


class CandidateApplicationsView(AuthenticatedView):
    @extend_schema(responses=ApplicationSerializer(many=True))
    def get(self, request: Request) -> Response:
        queryset = (
            Application.objects.filter(candidate_id=authenticated_user(request).id)
            .select_related("contact_request")
            .prefetch_related("events")
            .order_by("-created_at", "-id")
        )
        data = [application_response(application, candidate=True) for application in queryset]
        return privacy_headers(Response(ApplicationSerializer(data, many=True).data))


class EmployerApplicationsView(AuthenticatedView):
    @extend_schema(responses=ApplicationSerializer(many=True))
    def get(self, request: Request) -> Response:
        queryset = company_applications(authenticated_user(request).id)
        items = list(
            queryset.select_related("contact_request")
            .prefetch_related("events")
            .order_by("-created_at", "-id")
        )
        active_candidates = set(
            active_verified_user_ids().filter(user_id__in={item.candidate_id for item in items})
        )
        revisions = JobChange.objects.filter(
            job_id__in={item.job_id for item in items},
            revision__in={item.job_revision for item in items},
        ).values_list("job_id", "revision", "content")
        revisions_by_key = {(job_id, rev): entry for job_id, rev, entry in revisions}
        evidence_context = application_evidence_context(
            {
                entry["id"]
                for item in items
                if not hides_candidate_details(item, getattr(item, "company_role", ""))
                for entry in item.evidence_snapshot
            }
        )
        data = [
            application_response(
                item,
                candidate=False,
                candidate_active=item.candidate_id in active_candidates,
                job_content=revisions_by_key.get((item.job_id, item.job_revision)),
                company_role=getattr(item, "company_role", ""),
                evidence_context=evidence_context,
            )
            for item in items
        ]
        return privacy_headers(Response(ApplicationSerializer(data, many=True).data))


class ApplicationStatusView(AuthenticatedView):
    @extend_schema(request=StatusInput, responses={204: None})
    def put(self, request: Request, application_id: uuid.UUID) -> Response:
        serializer = StatusInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        change_status(
            authenticated_user(request).id, application_id, data["version"], data["status"]
        )
        return privacy_headers(Response(status=204))
