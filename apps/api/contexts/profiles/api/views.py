import uuid
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import (
    DigestSessionAuthentication,
    authenticated_user,
    optional_authenticated_user_id,
)
from contexts.identity.selectors import get_user_email_and_locale
from contexts.identity.services import set_user_locale
from contexts.profiles.api.serializers import (
    GrantCreateSerializer,
    GrantRevokeSerializer,
    GrantSerializer,
    ProfileSerializer,
    VisibilitySerializer,
)
from contexts.profiles.models import CandidateProfile, VisibilityGrant
from contexts.profiles.policies import can_view_contacts, can_view_profile, grant_is_revoked
from contexts.profiles.selectors import (
    get_profile_by_public_id,
    list_profile_grants,
)
from contexts.profiles.services import (
    create_grant,
    ensure_profile,
    revoke_grant,
    set_visibility,
    update_profile,
)
from platform_api.problems import problem
from platform_api.responses import privacy_headers


def profile_payload(profile: CandidateProfile, include_contact: bool) -> dict[str, object]:
    email, locale = get_user_email_and_locale(profile.user_id)
    payload: dict[str, object] = {
        "id": profile.id,
        "locale": locale,
        "display_name": profile.display_name,
        "city": profile.city,
        "goal": profile.goal,
        "experience_years": profile.experience_years,
        "work_formats": profile.work_formats,
        "hours_per_week": profile.hours_per_week,
        "open_to_offers": profile.open_to_offers,
    }
    if include_contact:
        payload["contact_email"] = email
    return payload


class MyProfileView(AuthenticatedView):
    @extend_schema(responses={200: ProfileSerializer})
    def get(self, request: Request) -> Response:
        user = authenticated_user(request)
        profile = ensure_profile(user.id)
        return privacy_headers(Response(profile_payload(profile, include_contact=True)))

    @extend_schema(request=ProfileSerializer, responses={200: ProfileSerializer})
    def patch(self, request: Request) -> Response:
        user = authenticated_user(request)
        current = ensure_profile(user.id)
        serializer = ProfileSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return problem(
                request, code="validation_failed", status_code=422, detail="Profile is invalid."
            )
        try:
            values = {
                "locale": get_user_email_and_locale(user.id)[1],
                "display_name": current.display_name,
                "city": current.city,
                "goal": current.goal,
                "experience_years": current.experience_years,
                "work_formats": current.work_formats,
                "hours_per_week": current.hours_per_week,
                "open_to_offers": current.open_to_offers,
            }
            values.update(serializer.validated_data)
            locale = values.pop("locale")
            profile = update_profile(user_id=user.id, **values)
            set_user_locale(user_id=user.id, locale=locale)
        except ValueError:
            return problem(
                request, code="validation_failed", status_code=422, detail="Profile is invalid."
            )
        return privacy_headers(Response(profile_payload(profile, include_contact=True)))


class MyVisibilityView(AuthenticatedView):
    @extend_schema(responses={200: VisibilitySerializer})
    def get(self, request: Request) -> Response:
        profile = ensure_profile(authenticated_user(request).id)
        return privacy_headers(
            Response({"mode": profile.visibility.mode, "public_id": profile.visibility.public_id})
        )

    @extend_schema(request=VisibilitySerializer, responses={200: VisibilitySerializer})
    def put(self, request: Request) -> Response:
        serializer = VisibilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        visibility = set_visibility(
            user_id=authenticated_user(request).id, mode=serializer.validated_data["mode"]
        )
        return privacy_headers(
            Response({"mode": visibility.mode, "public_id": visibility.public_id})
        )


class MyGrantListCreateView(AuthenticatedView):
    @extend_schema(responses={200: GrantSerializer(many=True)})
    def get(self, request: Request) -> Response:
        profile = ensure_profile(authenticated_user(request).id)
        items = [
            {
                "id": grant.id,
                "organization_id": grant.organization_id,
                "purpose": grant.purpose,
                "contact_access": grant.contact_access,
                "expires_at": grant.expires_at,
                "revoked": grant_is_revoked(grant),
            }
            for grant in list_profile_grants(profile)
        ]
        return privacy_headers(Response(items))

    @extend_schema(request=GrantCreateSerializer, responses={201: GrantSerializer})
    def post(self, request: Request) -> Response:
        serializer = GrantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            grant = create_grant(
                user_id=authenticated_user(request).id, **serializer.validated_data
            )
        except ValueError:
            return problem(
                request, code="validation_failed", status_code=422, detail="Grant is invalid."
            )
        return privacy_headers(
            Response(
                {
                    "id": grant.id,
                    "organization_id": grant.organization_id,
                    "purpose": grant.purpose,
                    "contact_access": grant.contact_access,
                    "expires_at": grant.expires_at,
                    "revoked": False,
                },
                status=201,
            )
        )


class MyGrantRevokeView(AuthenticatedView):
    @extend_schema(request=GrantRevokeSerializer, responses={200: GrantSerializer})
    def post(self, request: Request, grant_id: uuid.UUID) -> Response:
        serializer = GrantRevokeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            revoke_grant(
                user_id=authenticated_user(request).id,
                grant_id=grant_id,
                reason=serializer.validated_data.get("reason", ""),
            )
        except ValueError, VisibilityGrant.DoesNotExist:
            return problem(request, code="not_found", status_code=404, detail="Not found.")
        return privacy_headers(Response({"status": "revoked"}))


class PublicProfileView(APIView):
    authentication_classes = [DigestSessionAuthentication]
    permission_classes: list[type[Any]] = []

    @extend_schema(responses={200: ProfileSerializer})
    def get(self, request: Request, public_id: uuid.UUID) -> Response:
        try:
            profile = get_profile_by_public_id(public_id)
        except CandidateProfile.DoesNotExist:
            return privacy_headers(
                problem(request, code="not_found", status_code=404, detail="Not found.")
            )
        viewer_user_id = optional_authenticated_user_id(request)
        if not can_view_profile(profile, viewer_user_id):
            return privacy_headers(
                problem(request, code="not_found", status_code=404, detail="Not found.")
            )
        return privacy_headers(
            Response(
                profile_payload(profile, include_contact=can_view_contacts(profile, viewer_user_id))
            )
        )
