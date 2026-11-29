import uuid

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.identity.selectors import get_user_email_and_locale
from contexts.orgs.api.serializers import (
    InvitationAcceptSerializer,
    InvitationCreateSerializer,
    InvitationResponseSerializer,
    VerificationDecisionSerializer,
)
from contexts.orgs.models import Organization
from contexts.orgs.services import (
    IdempotencyMismatchError,
    InvalidInvitationError,
    InvitationForbiddenError,
    accept_invitation,
    create_invitation,
    set_organization_verification,
)
from platform_api.problems import problem


class OrganizationVerificationView(AuthenticatedView):
    @extend_schema(request=VerificationDecisionSerializer, responses={204: None})
    def put(self, request: Request, organization_id: uuid.UUID) -> Response:
        serializer = VerificationDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            set_organization_verification(
                actor=authenticated_user(request).id,
                organization_id=organization_id,
                verified=serializer.validated_data["verified"],
                reason=serializer.validated_data["reason"],
            )
        except PermissionError:
            return problem(request, code="forbidden", status_code=403, detail="Forbidden.")
        except Organization.DoesNotExist:
            return problem(request, code="not_found", status_code=404, detail="Not found.")
        return Response(status=204)


class InvitationCreateView(AuthenticatedView):
    @extend_schema(
        request=InvitationCreateSerializer, responses={201: InvitationResponseSerializer}
    )
    def post(self, request: Request, organization_id: uuid.UUID) -> Response:
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_key = request.headers.get("Idempotency-Key")
        try:
            idempotency_key = uuid.UUID(raw_key or "")
        except ValueError:
            return problem(
                request,
                code="validation_failed",
                status_code=422,
                detail="A valid Idempotency-Key is required.",
            )
        try:
            invitation, dev_link = create_invitation(
                actor_user_id=authenticated_user(request).id,
                organization_id=organization_id,
                email=serializer.validated_data["email"],
                idempotency_key=idempotency_key,
            )
        except InvitationForbiddenError:
            return problem(request, code="not_found", status_code=404, detail="Not found.")
        except IdempotencyMismatchError:
            return problem(
                request,
                code="idempotency_mismatch",
                status_code=422,
                detail="Idempotency key was used with different data.",
            )
        return Response(
            {"id": invitation.id, "status": "created", "dev_link": dev_link}, status=201
        )


class InvitationAcceptView(AuthenticatedView):
    @extend_schema(
        request=InvitationAcceptSerializer, responses={200: InvitationResponseSerializer}
    )
    def post(self, request: Request) -> Response:
        serializer = InvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticated_user(request)
        email, _ = get_user_email_and_locale(user.id)
        try:
            membership = accept_invitation(
                actor_user_id=user.id,
                actor_email=email,
                raw=serializer.validated_data["token"],
            )
        except InvalidInvitationError:
            return problem(
                request,
                code="invalid_token",
                status_code=400,
                detail="Token is invalid or expired.",
            )
        return Response({"id": membership.id, "status": "accepted"})
