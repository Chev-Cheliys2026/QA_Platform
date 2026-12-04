from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from contexts.jobs.models import Job
from contexts.jobs.services import EMPLOYER_TRANSITIONS, STAFF_TRANSITIONS
from contexts.skills.selectors import known_skill_slugs
from platform_api.skill_levels import SkillLevel


class JobContentSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=160)
    level = serializers.ChoiceField(choices=("intern", "junior", "middle", "senior", "lead"))
    location = serializers.CharField(max_length=120, allow_blank=True, default="")
    work_format = serializers.ChoiceField(choices=("onsite", "hybrid", "remote"))
    employment = serializers.ChoiceField(
        choices=("full_time", "part_time", "contract", "internship")
    )
    salary_min = serializers.IntegerField(
        min_value=0, max_value=10**12, allow_null=True, default=None
    )
    salary_max = serializers.IntegerField(
        min_value=0, max_value=10**12, allow_null=True, default=None
    )
    currency = serializers.RegexField(r"^[A-Z]{3}$", allow_blank=True, default="")
    required_skills = serializers.ListField(
        child=serializers.SlugField(max_length=80), max_length=50, default=list
    )
    required_skill_levels = serializers.DictField(
        child=serializers.ChoiceField(choices=SkillLevel.choices), required=False, default=dict
    )
    preferred_skills = serializers.ListField(
        child=serializers.SlugField(max_length=80), max_length=50, default=list
    )
    languages = serializers.ListField(
        child=serializers.CharField(max_length=40), max_length=12, default=list
    )
    closes_at = serializers.DateTimeField(allow_null=True, default=None)
    stages = serializers.ListField(
        child=serializers.CharField(max_length=120), max_length=12, default=list
    )
    application_policy = serializers.ChoiceField(
        choices=("verified_required", "open"), default="verified_required"
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        low, high = attrs["salary_min"], attrs["salary_max"]
        if (low is None) != (high is None) or bool(attrs["currency"]) != (low is not None):
            raise serializers.ValidationError("Salary requires both bounds and a currency.")
        if low is not None and high is not None and low > high:
            raise serializers.ValidationError("Salary minimum exceeds maximum.")
        if attrs["work_format"] != "remote" and not attrs["location"]:
            raise serializers.ValidationError(
                {"location": "Location is required for this work format."}
            )
        skills = attrs["required_skills"] + attrs["preferred_skills"]
        if len(set(skills)) != len(skills) or known_skill_slugs(set(skills)) != set(skills):
            raise serializers.ValidationError("Skills must be known and unique across both lists.")
        if not set(attrs["required_skill_levels"]).issubset(attrs["required_skills"]):
            raise serializers.ValidationError(
                {"required_skill_levels": "Minimum levels are only allowed for required skills."}
            )
        return attrs


class JobEditSerializer(JobContentSerializer):
    revision = serializers.IntegerField(min_value=1, write_only=True)


class JobActionSerializer(serializers.Serializer[Any]):
    revision = serializers.IntegerField(min_value=1)
    action = serializers.ChoiceField(choices=[*EMPLOYER_TRANSITIONS, *STAFF_TRANSITIONS])
    reason = serializers.SlugField(max_length=80, default="", allow_blank=True)


class JobSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    organization_id = serializers.UUIDField()
    state = serializers.SerializerMethodField()
    revision = serializers.IntegerField()
    content = JobContentSerializer()

    @extend_schema_field(serializers.ChoiceField(choices=Job.State.values))
    def get_state(self, job: Job) -> str:
        if (
            job.state in (Job.State.PUBLISHED, Job.State.PAUSED)
            and job.closes_at is not None
            and job.closes_at <= timezone.now()
        ):
            return Job.State.EXPIRED
        return job.state


class JobChangeSerializer(serializers.Serializer[Any]):
    revision = serializers.IntegerField()
    state = serializers.CharField()
    content = JobContentSerializer()
    reason = serializers.CharField()
    actor_user_id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
