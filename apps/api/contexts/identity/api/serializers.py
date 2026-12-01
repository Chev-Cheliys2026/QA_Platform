from typing import Any

from rest_framework import serializers

from contexts.identity.models import User


class ApiSerializer(serializers.Serializer[Any]):
    pass


class RegisterSerializer(ApiSerializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, write_only=True, trim_whitespace=False)
    locale = serializers.ChoiceField(choices=User.Locale.choices)
    consent_document_ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False, max_length=8
    )


class TokenSerializer(ApiSerializer):
    token = serializers.CharField(max_length=512, write_only=True)


class LoginSerializer(ApiSerializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, write_only=True, trim_whitespace=False)


class PasswordResetRequestSerializer(ApiSerializer):
    email = serializers.EmailField(max_length=254)


class PasswordResetConfirmSerializer(TokenSerializer):
    new_password = serializers.CharField(max_length=256, write_only=True, trim_whitespace=False)


class TwoFactorSerializer(ApiSerializer):
    challenge_token = serializers.CharField(max_length=512, write_only=True)
    code = serializers.CharField(min_length=6, max_length=32, write_only=True)


class TotpCodeSerializer(ApiSerializer):
    code = serializers.CharField(min_length=6, max_length=6, write_only=True)


class AuthStatusSerializer(ApiSerializer):
    status = serializers.CharField()


class LoginResponseSerializer(AuthStatusSerializer):
    requires_2fa = serializers.BooleanField(required=False)
    challenge_token = serializers.CharField(required=False)


class MeSerializer(ApiSerializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    locale = serializers.CharField()
    email_verified = serializers.BooleanField()
    is_employer = serializers.BooleanField()
    is_reviewer = serializers.BooleanField()
    is_staff = serializers.BooleanField()


class TotpEnrollmentSerializer(ApiSerializer):
    secret = serializers.CharField()
    recovery_codes = serializers.ListField(child=serializers.CharField())
