from typing import Any

from rest_framework import serializers


class ApiSerializer(serializers.Serializer[Any]):
    pass


class VerificationDecisionSerializer(ApiSerializer):
    verified = serializers.BooleanField()
    reason = serializers.SlugField(max_length=80)


class InvitationCreateSerializer(ApiSerializer):
    email = serializers.EmailField(max_length=254)


class InvitationAcceptSerializer(ApiSerializer):
    token = serializers.CharField(max_length=512, write_only=True)


class InvitationResponseSerializer(ApiSerializer):
    id = serializers.UUIDField()
    status = serializers.CharField()
    dev_link = serializers.CharField(required=False, allow_null=True)
