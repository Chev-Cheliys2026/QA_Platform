from typing import Any

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.evidence.selectors import application_evidence_snapshot
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.jobs.api.serializers import JobSerializer
from contexts.jobs.selectors import public_jobs
from contexts.matching.services import coverage, opportunity_order
from contexts.profiles.selectors import application_profile_snapshot
from platform_api.responses import privacy_headers


class Preferences(serializers.Serializer[Any]):
    level = serializers.ChoiceField(
        choices=("intern", "junior", "middle", "senior", "lead"), required=False
    )
    work_format = serializers.ChoiceField(choices=("onsite", "hybrid", "remote"), required=False)
    languages = serializers.CharField(max_length=200, required=False, allow_blank=True)


class OpportunitySerializer(serializers.Serializer[Any]):
    job = JobSerializer()
    confirmed = serializers.ListField(child=serializers.CharField())
    missing = serializers.ListField(child=serializers.CharField())
    level_matches = serializers.BooleanField(allow_null=True)
    format_matches = serializers.BooleanField(allow_null=True)
    language_matches = serializers.BooleanField(allow_null=True)


class OpportunitiesView(AuthenticatedView):
    @extend_schema(
        responses=OpportunitySerializer(many=True),
        parameters=[
            OpenApiParameter("level", str),
            OpenApiParameter("work_format", str),
            OpenApiParameter("languages", str, description="Comma-separated languages."),
        ],
    )
    def get(self, request: Request) -> Response:
        preferences = Preferences(data=request.query_params)
        preferences.is_valid(raise_exception=True)
        data = preferences.validated_data
        actor = authenticated_user(request).id
        evidence = application_evidence_snapshot(actor)
        level = data.get("level")
        work_format = data.get("work_format")
        profile_formats = application_profile_snapshot(actor).get("work_formats")
        formats = (
            [work_format]
            if work_format
            else (profile_formats if isinstance(profile_formats, list) else [])
        )
        languages = {
            entry.strip().casefold()
            for entry in data.get("languages", "").split(",")
            if entry.strip()
        }
        rows = []
        for job in public_jobs():
            explanation = coverage(
                job.content["required_skills"], evidence, job.content.get("required_skill_levels")
            )
            job_languages = {value.strip().casefold() for value in job.content["languages"]}
            rows.append(
                {
                    "job": job,
                    "confirmed": explanation["confirmed"],
                    "missing": explanation["missing"],
                    "level_matches": job.content["level"] == level if level else None,
                    "format_matches": job.content["work_format"] in formats if formats else None,
                    "language_matches": job_languages.issubset(languages) if languages else None,
                }
            )
        rows.sort(key=opportunity_order, reverse=True)
        return privacy_headers(Response(OpportunitySerializer(rows, many=True).data))
