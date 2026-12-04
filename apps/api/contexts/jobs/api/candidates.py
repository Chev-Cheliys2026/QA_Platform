import uuid
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.evidence.api.serializers import EvidenceIssuerSerializer
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.jobs.access import candidate_matching_jobs
from contexts.jobs.candidate_matching import candidate_matches
from platform_api.responses import privacy_headers
from platform_api.skill_levels import SkillLevel


class CandidateMatchQuery(serializers.Serializer[Any]):
    page = serializers.IntegerField(default=1, min_value=1)
    page_size = serializers.IntegerField(default=20, min_value=1, max_value=50)
    minimum_level = serializers.ChoiceField(choices=SkillLevel.choices, required=False)
    platform_only = serializers.BooleanField(default=False)


class CandidateMatchEvidenceSerializer(EvidenceIssuerSerializer):
    skill_slug = serializers.SlugField()
    valid_until = serializers.DateTimeField()
    verification_path = serializers.CharField()
    assignment_path = serializers.CharField(allow_null=True)
    expiring_soon = serializers.BooleanField()
    needs_attention = serializers.BooleanField()


class CandidateMatchSerializer(serializers.Serializer[Any]):
    profile_id = serializers.UUIDField()
    display_name = serializers.CharField(allow_blank=True)
    confirmed = serializers.ListField(child=serializers.SlugField())
    missing = serializers.ListField(child=serializers.SlugField())
    evidence = CandidateMatchEvidenceSerializer(many=True)


class CandidateMatchPageSerializer(serializers.Serializer[Any]):
    job_title = serializers.CharField()
    required_skills = serializers.ListField(child=serializers.SlugField())
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    pages = serializers.IntegerField()
    results = CandidateMatchSerializer(many=True)


class MatchingJobSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    organization_id = serializers.UUIDField()
    title = serializers.CharField(source="content.title")


class MatchingJobListView(AuthenticatedView):
    @extend_schema(responses=MatchingJobSerializer(many=True))
    def get(self, request: Request) -> Response:
        jobs = candidate_matching_jobs(authenticated_user(request).id).order_by("-id")
        return privacy_headers(Response(MatchingJobSerializer(jobs, many=True).data))


class JobCandidatesView(AuthenticatedView):
    @extend_schema(parameters=[CandidateMatchQuery], responses=CandidateMatchPageSerializer)
    def get(self, request: Request, job_id: uuid.UUID) -> Response:
        query = CandidateMatchQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        values = query.validated_data
        data = candidate_matches(
            authenticated_user(request).id,
            job_id,
            page_number=values["page"],
            page_size=values["page_size"],
            minimum_level=values.get("minimum_level"),
            platform_only=values["platform_only"],
        )
        return privacy_headers(Response(CandidateMatchPageSerializer(data).data))
