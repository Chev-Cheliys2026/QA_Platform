import uuid
from datetime import datetime
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.identity.selectors import is_active_staff
from contexts.jobs.api.serializers import (
    JobActionSerializer,
    JobChangeSerializer,
    JobContentSerializer,
    JobEditSerializer,
    JobSerializer,
)
from contexts.jobs.models import Job, JobChange
from contexts.jobs.selectors import moderation_queue, owner_jobs, public_jobs
from contexts.jobs.services import create_job, edit_job, transition
from contexts.orgs.api.serializers import OrganizationSummarySerializer
from contexts.orgs.selectors import job_organizations
from platform_api.responses import privacy_headers


def private_json(data: Any) -> Response:
    return privacy_headers(Response(data))


def _content(data: Any) -> tuple[dict[str, Any], datetime | None]:
    content = dict(data)
    closes_at = content["closes_at"]
    content["closes_at"] = closes_at.isoformat() if closes_at is not None else None
    return content, closes_at


class JobOrganizationListView(AuthenticatedView):
    @extend_schema(responses=OrganizationSummarySerializer(many=True))
    def get(self, request: Request) -> Response:
        organizations = job_organizations(authenticated_user(request).id)
        return private_json(OrganizationSummarySerializer(organizations, many=True).data)


class OwnJobListView(AuthenticatedView):
    @extend_schema(responses=JobSerializer(many=True))
    def get(self, request: Request) -> Response:
        return private_json(
            JobSerializer(owner_jobs(authenticated_user(request).id), many=True).data
        )


class JobCreateView(AuthenticatedView):
    @extend_schema(request=JobContentSerializer, responses={201: JobSerializer})
    def post(self, request: Request, organization_id: uuid.UUID) -> Response:
        serializer = JobContentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = create_job(
            authenticated_user(request).id, organization_id, *_content(serializer.validated_data)
        )
        return Response(JobSerializer(job).data, status=201)


class OwnJobView(AuthenticatedView):
    @extend_schema(request=JobEditSerializer, responses=JobSerializer)
    def put(self, request: Request, job_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        job = get_object_or_404(owner_jobs(actor), pk=job_id)
        serializer = JobEditSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        revision = data.pop("revision")
        return private_json(JobSerializer(edit_job(actor, job, revision, *_content(data))).data)


class JobActionView(AuthenticatedView):
    @extend_schema(request=JobActionSerializer, responses=JobSerializer)
    def post(self, request: Request, job_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        serializer = JobActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data["action"] in ("publish", "reject"):
            if not is_active_staff(actor):
                raise PermissionDenied()
            job = get_object_or_404(Job, pk=job_id)
        else:
            job = get_object_or_404(owner_jobs(actor), pk=job_id)
        result = transition(actor, job, data["revision"], data["action"], data["reason"])
        return private_json(JobSerializer(result).data)


class JobHistoryView(AuthenticatedView):
    @extend_schema(responses=JobChangeSerializer(many=True))
    def get(self, request: Request, job_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        jobs = Job.objects.all() if is_active_staff(actor) else owner_jobs(actor)
        if not jobs.filter(pk=job_id).exists():
            raise NotFound()
        history = JobChange.objects.filter(job_id=job_id).order_by("-revision")
        return private_json(JobChangeSerializer(history, many=True).data)


class StaffJobListView(AuthenticatedView):
    @extend_schema(responses=JobSerializer(many=True))
    def get(self, request: Request) -> Response:
        if not is_active_staff(authenticated_user(request).id):
            raise PermissionDenied()
        return private_json(JobSerializer(moderation_queue(), many=True).data)


class PublicJobListView(APIView):
    authentication_classes = []
    permission_classes = []

    @extend_schema(responses=JobSerializer(many=True))
    def get(self, request: Request) -> Response:
        return private_json(JobSerializer(public_jobs(), many=True).data)


class PublicJobView(APIView):
    authentication_classes = []
    permission_classes = []

    @extend_schema(responses=JobSerializer)
    def get(self, request: Request, job_id: uuid.UUID) -> Response:
        return private_json(JobSerializer(get_object_or_404(public_jobs(), pk=job_id)).data)
