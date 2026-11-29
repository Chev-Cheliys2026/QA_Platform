import uuid
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.generics import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.identity.selectors import verified_team_emails
from contexts.jobs.access import set_job_access
from contexts.jobs.models import JobAccess
from contexts.jobs.selectors import owner_jobs
from contexts.orgs.selectors import active_job_team_ids
from platform_api.responses import privacy_headers


class JobAccessInput(serializers.Serializer[Any]):
    role = serializers.ChoiceField(choices=JobAccess.Role.values, allow_null=True)


class JobAccessMemberSerializer(JobAccessInput):
    user_id = serializers.UUIDField()
    email = serializers.EmailField()


class JobAccessView(AuthenticatedView):
    @extend_schema(responses=JobAccessMemberSerializer(many=True))
    def get(self, request: Request, job_id: uuid.UUID) -> Response:
        job = get_object_or_404(owner_jobs(authenticated_user(request).id), pk=job_id)
        members = verified_team_emails(list(active_job_team_ids(job.organization_id)))
        roles = dict(job.access_assignments.values_list("user_id", "role"))
        records = [
            {"user_id": member, "email": email, "role": roles.get(member)}
            for member, email in sorted(members.items(), key=lambda item: item[1])
        ]
        return privacy_headers(Response(JobAccessMemberSerializer(records, many=True).data))


class JobAccessMemberView(AuthenticatedView):
    @extend_schema(request=JobAccessInput, responses={204: None})
    def put(self, request: Request, job_id: uuid.UUID, user_id: uuid.UUID) -> Response:
        serializer = JobAccessInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        set_job_access(
            authenticated_user(request).id, job_id, user_id, serializer.validated_data["role"]
        )
        return privacy_headers(Response(status=204))
