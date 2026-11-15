from typing import Any

from rest_framework import serializers


class ApiSerializer(serializers.Serializer[Any]):
    pass


class LegalDocumentSerializer(ApiSerializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    version = serializers.CharField()
    locale = serializers.CharField()
    purpose = serializers.CharField()
    content_template = serializers.CharField()
    legal_review_required = serializers.BooleanField(source="is_demo")


class ConsentReceiptSerializer(ApiSerializer):
    id = serializers.UUIDField()
    purpose = serializers.CharField()
    locale = serializers.CharField()
    accepted_at = serializers.DateTimeField()


class ConsentWithdrawSerializer(ApiSerializer):
    receipt_id = serializers.UUIDField()
