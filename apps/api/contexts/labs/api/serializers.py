from typing import Any

from rest_framework import serializers

from platform_api.skill_levels import SkillLevel


class ApiSerializer(serializers.Serializer[Any]):
    pass


class UnlockRuleSerializer(ApiSerializer):
    minimum_level = serializers.IntegerField(allow_null=True)
    skill_slug = serializers.SlugField(allow_null=True)
    confirmed_level = serializers.ChoiceField(choices=SkillLevel.choices, allow_null=True)


class LabTemplateSerializer(ApiSerializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    title_key = serializers.CharField()
    version = serializers.CharField()
    build = serializers.CharField()
    is_training = serializers.BooleanField()
    difficulty = serializers.ChoiceField(choices=SkillLevel.choices)
    locked = serializers.BooleanField()
    unlock_rule = UnlockRuleSerializer(allow_null=True)


class LabSessionSerializer(ApiSerializer):
    id = serializers.UUIDField()
    state = serializers.CharField()
    seed = serializers.IntegerField()
    report_build = serializers.CharField()
    build = serializers.CharField()
    expires_at = serializers.DateTimeField()
    reset_count = serializers.IntegerField()
    reset_limit = serializers.IntegerField()


class LabSessionCreatedSerializer(LabSessionSerializer):
    launch_action = serializers.URLField()
    launch_token = serializers.CharField(write_only=True)


class LabResetSerializer(ApiSerializer):
    reset_count = serializers.IntegerField()
    reset_limit = serializers.IntegerField()


class LabLaunchSerializer(ApiSerializer):
    launch_token = serializers.CharField(max_length=256)


class LabBehaviorSerializer(ApiSerializer):
    key = serializers.CharField()
    params = serializers.DictField()


class LabLaunchResponseSerializer(ApiSerializer):
    session_id = serializers.UUIDField()
    access_token = serializers.CharField(write_only=True)
    build = serializers.CharField()
    expires_at = serializers.DateTimeField()
    locale = serializers.CharField()
    behaviors = LabBehaviorSerializer(many=True)


class LabTraceSerializer(ApiSerializer):
    version = serializers.IntegerField()
    session_id = serializers.UUIDField()
    seq = serializers.IntegerField(min_value=1)
    kind = serializers.CharField(max_length=64)
    timestamp = serializers.DateTimeField()
    nonce = serializers.CharField(max_length=64)
    payload = serializers.DictField()


class LabRuntimeStateSerializer(ApiSerializer):
    session_id = serializers.UUIDField()
    access_token = serializers.CharField(write_only=True)


class LabRuntimeStateResponseSerializer(ApiSerializer):
    state = serializers.CharField()
    reset_count = serializers.IntegerField()
    expires_at = serializers.DateTimeField()


class BookingCheckInputSerializer(serializers.Serializer[Any]):
    hours = serializers.ChoiceField(choices=[23, 24, 25])


class BookingCheckResultSerializer(serializers.Serializer[Any]):
    result = serializers.ChoiceField(choices=["cancelled", "blocked"])
