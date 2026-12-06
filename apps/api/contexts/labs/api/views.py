import uuid
from typing import Any

from django.conf import settings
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
from contexts.labs.api.serializers import (
    BookingCheckInputSerializer,
    BookingCheckResultSerializer,
    LabLaunchResponseSerializer,
    LabLaunchSerializer,
    LabResetSerializer,
    LabRuntimeStateResponseSerializer,
    LabRuntimeStateSerializer,
    LabSessionCreatedSerializer,
    LabSessionSerializer,
    LabTemplateSerializer,
    LabTraceSerializer,
)
from contexts.labs.models import LabSession, LabTemplate, LabTemplateVersion
from contexts.labs.selectors import active_lab_sessions, session_for_user
from contexts.labs.services import (
    BookingCheckUnavailableError,
    IdempotencyMismatchError,
    InvalidLabTokenError,
    InvalidTraceError,
    InvalidTransitionError,
    LabLockedError,
    QuotaExceededError,
    ResetLimitError,
    create_session,
    exchange_launch_token,
    finish_session,
    record_trace,
    reset_session,
    run_booking_check,
    validate_access_token,
)
from contexts.labs.unlocks import effective_rule, entitlement_for
from platform_api.problems import problem
from platform_api.responses import privacy_headers


def session_payload(session: LabSession) -> dict[str, object]:
    return {
        "id": session.id,
        "state": session.state,
        "seed": session.seed,
        "report_build": f"{session.template_version.build}-{session.seed}",
        "build": session.template_version.build,
        "expires_at": session.ttl_expires_at,
        "reset_count": session.reset_count,
        "reset_limit": session.template_version.reset_limit,
    }


class LabListView(APIView):
    authentication_classes = [DigestSessionAuthentication]
    permission_classes: list[type[Any]] = []

    @extend_schema(responses={200: LabTemplateSerializer(many=True)})
    def get(self, request: Request) -> Response:
        versions = (
            LabTemplateVersion.objects.filter(template__is_training=True, is_published=True)
            .select_related("template")
            .order_by("template__created_at", "template_id")
        )
        catalog = [
            (version, effective_rule(version.unlock_rule, version.difficulty, version.skill_slug))
            for version in versions
        ]
        entitlement = entitlement_for(
            optional_authenticated_user_id(request), [rule for _, rule in catalog]
        )
        items = [
            {
                "id": version.template_id,
                "slug": version.template.slug,
                "title_key": version.template.title_key,
                "version": version.version,
                "build": version.build,
                "difficulty": version.difficulty,
                "is_training": version.template.is_training,
                "locked": not entitlement.allows(rule),
                "unlock_rule": rule.payload(),
            }
            for version, rule in catalog
        ]
        return privacy_headers(Response(LabTemplateSerializer(items, many=True).data))


class LabSessionCreateView(AuthenticatedView):
    @extend_schema(request=None, responses={201: LabSessionCreatedSerializer})
    def post(self, request: Request, template_id: uuid.UUID) -> Response:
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
            session, launch_token = create_session(
                user_id=authenticated_user(request).id,
                template_id=template_id,
                idempotency_key=idempotency_key,
            )
        except LabTemplate.DoesNotExist:
            return problem(request, code="not_found", status_code=404, detail="Not found.")
        except LabLockedError:
            return privacy_headers(
                problem(
                    request,
                    code="lab_locked",
                    status_code=403,
                    detail="Lab unlock requirements are not met.",
                )
            )
        except QuotaExceededError:
            return problem(
                request, code="quota_exceeded", status_code=403, detail="Lab quota exceeded."
            )
        except IdempotencyMismatchError:
            return problem(
                request,
                code="idempotency_mismatch",
                status_code=422,
                detail="Idempotency key was used with different data.",
            )
        payload = session_payload(session)
        payload.update(
            {"launch_action": settings.LAB_PUBLIC_LAUNCH_URL, "launch_token": launch_token}
        )
        return privacy_headers(Response(payload, status=201))


class ActiveLabSessionsView(AuthenticatedView):
    @extend_schema(responses={200: LabSessionSerializer(many=True)})
    def get(self, request: Request) -> Response:
        owner = authenticated_user(request).id
        payload = [session_payload(session) for session in active_lab_sessions(owner)]
        return privacy_headers(Response(payload))


class LabSessionDetailView(AuthenticatedView):
    @extend_schema(responses={200: LabSessionSerializer})
    def get(self, request: Request, session_id: uuid.UUID) -> Response:
        try:
            session = session_for_user(session_id, authenticated_user(request).id)
        except LabSession.DoesNotExist:
            return privacy_headers(
                problem(request, code="not_found", status_code=404, detail="Not found.")
            )
        return privacy_headers(Response(session_payload(session)))


class BookingCheckView(AuthenticatedView):
    @extend_schema(
        request=BookingCheckInputSerializer, responses={200: BookingCheckResultSerializer}
    )
    def post(self, request: Request, session_id: uuid.UUID) -> Response:
        serializer = BookingCheckInputSerializer(data=request.data)
        if not serializer.is_valid():
            return privacy_headers(
                problem(
                    request,
                    code="validation_failed",
                    status_code=422,
                    detail="Invalid booking time.",
                )
            )
        try:
            result = run_booking_check(
                user_id=authenticated_user(request).id,
                session_id=session_id,
                hours=serializer.validated_data["hours"],
            )
        except LabSession.DoesNotExist:
            return privacy_headers(
                problem(request, code="not_found", status_code=404, detail="Not found.")
            )
        except InvalidTransitionError:
            return privacy_headers(
                problem(
                    request, code="invalid_transition", status_code=409, detail="Lab session ended."
                )
            )
        except BookingCheckUnavailableError:
            return privacy_headers(
                problem(
                    request,
                    code="booking_check_unavailable",
                    status_code=503,
                    detail="Booking lab is temporarily unavailable.",
                )
            )
        return privacy_headers(Response({"result": result}))


class LabSessionResetView(AuthenticatedView):
    @extend_schema(request=None, responses={200: LabResetSerializer})
    def post(self, request: Request, session_id: uuid.UUID) -> Response:
        try:
            reset = reset_session(user_id=authenticated_user(request).id, session_id=session_id)
        except LabSession.DoesNotExist:
            return problem(request, code="not_found", status_code=404, detail="Not found.")
        except InvalidTransitionError:
            return problem(
                request,
                code="invalid_transition",
                status_code=409,
                detail="Session cannot be reset in its current state.",
            )
        except ResetLimitError:
            return problem(
                request, code="quota_exceeded", status_code=403, detail="Reset quota exceeded."
            )
        return privacy_headers(
            Response(
                {
                    "reset_count": reset.number,
                    "reset_limit": reset.session.template_version.reset_limit,
                }
            )
        )


class LabSessionFinishView(AuthenticatedView):
    @extend_schema(request=None, responses={200: LabSessionSerializer})
    def post(self, request: Request, session_id: uuid.UUID) -> Response:
        try:
            session = finish_session(user_id=authenticated_user(request).id, session_id=session_id)
        except LabSession.DoesNotExist:
            return problem(request, code="not_found", status_code=404, detail="Not found.")
        except InvalidTransitionError:
            return problem(
                request,
                code="invalid_transition",
                status_code=409,
                detail="Session cannot finish in its current state.",
            )
        return privacy_headers(Response(session_payload(session)))


class InternalLabLaunchView(APIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=LabLaunchSerializer, responses={200: LabLaunchResponseSerializer})
    def post(self, request: Request) -> Response:
        serializer = LabLaunchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            session, access_token, behaviors = exchange_launch_token(
                serializer.validated_data["launch_token"]
            )
        except InvalidLabTokenError:
            return problem(request, code="invalid_token", status_code=400, detail="Invalid token.")
        return Response(
            {
                "session_id": session.id,
                "access_token": access_token,
                "build": f"{session.template_version.build}-{session.seed}",
                "expires_at": session.ttl_expires_at,
                "locale": get_user_email_and_locale(session.user_id)[1],
                "behaviors": behaviors,
            }
        )


class InternalLabTraceView(APIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=LabTraceSerializer, responses={202: None})
    def post(self, request: Request) -> Response:
        serializer = LabTraceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        signature = request.headers.get("X-Lab-Signature", "")
        payload = dict(serializer.validated_data)
        payload["session_id"] = str(payload["session_id"])
        payload["timestamp"] = payload["timestamp"].isoformat()
        try:
            record_trace(payload, signature)
        except InvalidTraceError, LabSession.DoesNotExist:
            return problem(request, code="forbidden", status_code=403, detail="Trace was rejected.")
        return Response(status=202)


class InternalLabStateView(APIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(
        request=LabRuntimeStateSerializer,
        responses={200: LabRuntimeStateResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = LabRuntimeStateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            session = validate_access_token(
                session_id=serializer.validated_data["session_id"],
                raw_token=serializer.validated_data["access_token"],
            )
        except InvalidLabTokenError:
            return problem(request, code="invalid_token", status_code=400, detail="Invalid token.")
        return Response(
            {
                "state": session.state,
                "reset_count": session.reset_count,
                "expires_at": session.ttl_expires_at,
            }
        )
