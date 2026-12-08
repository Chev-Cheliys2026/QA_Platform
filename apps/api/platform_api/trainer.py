import uuid
from typing import Any

from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.identity.selectors import verified_email_and_locale
from contexts.platform.models import TrainerAttempt
from contexts.platform.trainer import (
    SCENARIOS,
    TrainerChoiceInvalid,
    TrainerConflict,
    answer_attempt,
    definition,
    start_attempt,
)
from platform_api.problems import problem
from platform_api.responses import privacy_headers

FEEDBACK = {
    "uz-Latn-UZ": {
        ("class-pass", 1): (
            "Jadval yoki tugma matni bepul ko‘chirish shartini aniqlashtirmaydi.",
            "Savol muddat, hisoblash boshlanishi va chegara shartini aniqlashtiradi.",
        ),
        ("library-seat", 1): (
            "Joy yoki eslatma haqidagi savol bron qachon bekor bo‘lishini aniqlashtirmaydi.",
            "Savol kechikish qachondan hisoblanishi va joy qaysi chegarada bo‘shashini "
            "aniqlashtiradi.",
        ),
    },
    "ru-UZ": {
        ("class-pass", 1): (
            "Расположение кнопки и её текст не уточняют условие бесплатного переноса.",
            "Вопрос уточняет срок, точку отсчёта и поведение на границе.",
        ),
        ("library-seat", 1): (
            "Вопрос о месте или напоминании не уточняет, когда отменяется бронь.",
            "Вопрос уточняет начало отсчёта и момент, в который место освобождается.",
        ),
    },
    "en": {
        ("class-pass", 1): (
            "A question about the button does not clarify the free rescheduling rule.",
            "The question clarifies the cutoff, its starting point and the boundary.",
        ),
        ("library-seat", 1): (
            "A question about the seat or reminder does not clarify when the booking ends.",
            "The question clarifies when the clock starts and when the seat is released.",
        ),
    },
}


class TrainerStartSerializer(serializers.Serializer[Any]):
    scenario = serializers.ChoiceField(choices=SCENARIOS)


class TrainerAnswerSerializer(serializers.Serializer[Any]):
    choice = serializers.CharField(max_length=24, trim_whitespace=False)


class TrainerAttemptSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    scenario = serializers.ChoiceField(choices=SCENARIOS)
    version = serializers.IntegerField()
    options = serializers.ListField(child=serializers.CharField())
    choice = serializers.CharField(allow_blank=True)
    accepted = serializers.BooleanField(allow_null=True)
    explanation = serializers.CharField(allow_null=True)
    created_at = serializers.DateTimeField()
    answered_at = serializers.DateTimeField(allow_null=True)


class TrainerHistorySerializer(serializers.Serializer[Any]):
    entries = TrainerAttemptSerializer(many=True)
    has_next = serializers.BooleanField()


class TrainerHistoryQuery(serializers.Serializer[Any]):
    page = serializers.IntegerField(default=1, min_value=1, max_value=10000)


def _actor(request: Request) -> tuple[uuid.UUID, str]:
    if not settings.DEBUG or not settings.PX5_TRAINER_SANDBOX:
        raise NotFound()
    user = authenticated_user(request)
    contact = verified_email_and_locale(user.id)
    if contact is None or not contact[0].endswith("@example.invalid"):
        raise NotFound()
    language = request.headers.get("Accept-Language", "")
    locale = language if language in FEEDBACK else contact[1]
    return user.id, locale if locale in FEEDBACK else "uz-Latn-UZ"


def _payload(attempt: TrainerAttempt, locale: str) -> dict[str, Any]:
    return {
        "id": attempt.id,
        "scenario": attempt.scenario,
        "version": attempt.version,
        "options": definition(attempt).options,
        "choice": attempt.choice,
        "accepted": attempt.accepted,
        "explanation": (
            FEEDBACK[locale][attempt.scenario, attempt.version][int(attempt.accepted)]
            if attempt.accepted is not None
            else None
        ),
        "created_at": attempt.created_at,
        "answered_at": attempt.answered_at,
    }


class MyTrainerAttemptsView(AuthenticatedView):
    @extend_schema(parameters=[TrainerHistoryQuery], responses=TrainerHistorySerializer)
    def get(self, request: Request) -> Response:
        user_id, locale = _actor(request)
        query = TrainerHistoryQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        start = (query.validated_data["page"] - 1) * 20
        rows = list(
            TrainerAttempt.objects.filter(user_id=user_id).order_by("-created_at", "-id")[
                start : start + 21
            ]
        )
        return privacy_headers(
            Response(
                TrainerHistorySerializer(
                    {
                        "entries": [_payload(row, locale) for row in rows[:20]],
                        "has_next": len(rows) > 20,
                    }
                ).data
            )
        )

    @extend_schema(
        request=TrainerStartSerializer,
        responses=TrainerAttemptSerializer,
        parameters=[
            OpenApiParameter("Idempotency-Key", uuid.UUID, OpenApiParameter.HEADER, required=True)
        ],
    )
    def post(self, request: Request) -> Response:
        user_id, locale = _actor(request)
        serializer = TrainerStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            key = uuid.UUID(request.headers.get("Idempotency-Key", ""))
        except ValueError:
            return problem(
                request, code="validation_failed", status_code=400, detail="Invalid request key."
            )
        try:
            attempt = start_attempt(user_id, serializer.validated_data["scenario"], key)
        except TrainerConflict:
            return problem(
                request, code="conflict", status_code=409, detail="Request key already used."
            )
        return privacy_headers(Response(TrainerAttemptSerializer(_payload(attempt, locale)).data))


class MyTrainerAnswerView(AuthenticatedView):
    @extend_schema(request=TrainerAnswerSerializer, responses=TrainerAttemptSerializer)
    def put(self, request: Request, attempt_id: uuid.UUID) -> Response:
        user_id, locale = _actor(request)
        serializer = TrainerAnswerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            attempt = answer_attempt(user_id, attempt_id, serializer.validated_data["choice"])
        except TrainerChoiceInvalid:
            return problem(
                request, code="validation_failed", status_code=400, detail="Unknown choice."
            )
        except TrainerConflict:
            return problem(
                request, code="conflict", status_code=409, detail="Attempt already answered."
            )
        return privacy_headers(Response(TrainerAttemptSerializer(_payload(attempt, locale)).data))
