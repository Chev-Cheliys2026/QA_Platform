import uuid
from typing import Any

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.evidence.api.serializers import RevocationSerializer
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.jobs import employer_tasks as tasks
from contexts.jobs.models import EmployerAssignment, EmployerOffer, EmployerTask
from contexts.skills.selectors import known_skill_slugs
from platform_api.responses import privacy_headers
from platform_api.skill_levels import SkillLevel


class TaskCreateSerializer(serializers.Serializer[Any]):
    organization_id = serializers.UUIDField()
    job_id = serializers.UUIDField(default=None, allow_null=True)
    application_id = serializers.UUIDField(default=None, allow_null=True)
    title = serializers.CharField(max_length=160)
    description = serializers.CharField(max_length=8000)
    criteria = serializers.CharField(max_length=4000)
    skills = serializers.DictField(child=serializers.ChoiceField(choices=SkillLevel.choices))
    deadline = serializers.DateTimeField()

    def validate_skills(self, value: dict[str, str]) -> dict[str, str]:
        if not 1 <= len(value) <= 20 or known_skill_slugs(set(value)) != set(value):
            raise ValidationError("Choose between 1 and 20 skills from the platform taxonomy.")
        return value


class TaskSerializer(TaskCreateSerializer):
    id = serializers.UUIDField()
    organization_label = serializers.CharField()
    status = serializers.SerializerMethodField()

    def get_status(self, task: EmployerTask) -> str:
        return "active" if task.deadline > timezone.now() else "expired"


class OfferSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    skill_slug = serializers.SlugField()
    level = serializers.ChoiceField(choices=SkillLevel.choices)
    state = serializers.ChoiceField(choices=EmployerOffer.State.choices)


class EmployerAssignmentSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    task = TaskSerializer()
    state = serializers.ChoiceField(choices=EmployerAssignment.State.choices)
    feedback = serializers.CharField(allow_blank=True)
    work = serializers.CharField(source="submission.work", default="")
    offers = OfferSerializer(many=True)


class EmployerAssignSerializer(serializers.Serializer[Any]):
    application_id = serializers.UUIDField(default=None, allow_null=True)
    candidate_profile_id = serializers.UUIDField(default=None, allow_null=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["application_id"] and attrs["candidate_profile_id"]:
            raise ValidationError("Choose an application or a candidate, not both.")
        return attrs


class WorkSerializer(serializers.Serializer[Any]):
    work = serializers.CharField(max_length=16000)


class ReviewSerializer(serializers.Serializer[Any]):
    passed = serializers.BooleanField()
    feedback = serializers.CharField(max_length=4000)


class OfferInput(serializers.Serializer[Any]):
    skill = serializers.SlugField(max_length=80)


class DecisionInput(serializers.Serializer[Any]):
    accept = serializers.BooleanField()


def validated(serializer: serializers.Serializer[Any]) -> Any:
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def assignment_response(assignment: EmployerAssignment, status_code: int = 200) -> Response:
    return privacy_headers(
        Response(EmployerAssignmentSerializer(assignment).data, status=status_code)
    )


class ManageTasksView(AuthenticatedView):
    @extend_schema(responses=TaskSerializer(many=True))
    def get(self, request: Request) -> Response:
        queryset = tasks.company_tasks(authenticated_user(request).id).order_by(
            "-created_at", "-id"
        )
        return privacy_headers(Response(TaskSerializer(queryset, many=True).data))

    @extend_schema(
        request=TaskCreateSerializer,
        responses={201: TaskSerializer},
        parameters=[
            OpenApiParameter("Idempotency-Key", uuid.UUID, OpenApiParameter.HEADER, required=True)
        ],
    )
    def post(self, request: Request) -> Response:
        try:
            key = uuid.UUID(request.headers.get("Idempotency-Key", ""))
        except ValueError as exc:
            raise ValidationError({"request": "A valid Idempotency-Key is required."}) from exc
        task = tasks.create_task(
            authenticated_user(request).id, key, validated(TaskCreateSerializer(data=request.data))
        )
        return privacy_headers(Response(TaskSerializer(task).data, status=201))


class TaskAssignmentsView(AuthenticatedView):
    @extend_schema(responses=EmployerAssignmentSerializer(many=True))
    def get(self, request: Request, task_id: uuid.UUID) -> Response:
        if not tasks.company_tasks(authenticated_user(request).id).filter(pk=task_id).exists():
            raise NotFound()
        queryset = (
            EmployerAssignment.objects.filter(task_id=task_id)
            .exclude(state=EmployerAssignment.State.CLOSED)
            .select_related("task", "submission")
            .prefetch_related("offers")
            .order_by("-created_at", "-id")
        )
        return privacy_headers(Response(EmployerAssignmentSerializer(queryset, many=True).data))

    @extend_schema(request=EmployerAssignSerializer, responses={201: EmployerAssignmentSerializer})
    def post(self, request: Request, task_id: uuid.UUID) -> Response:
        result = tasks.assign_task(
            authenticated_user(request).id,
            task_id,
            **validated(EmployerAssignSerializer(data=request.data)),
        )
        return assignment_response(result, 201)


class MyAssignmentsView(AuthenticatedView):
    @extend_schema(responses=EmployerAssignmentSerializer(many=True))
    def get(self, request: Request) -> Response:
        queryset = (
            EmployerAssignment.objects.filter(candidate_id=authenticated_user(request).id)
            .select_related("task", "submission")
            .prefetch_related("offers")
            .order_by("-created_at", "-id")
        )
        return privacy_headers(Response(EmployerAssignmentSerializer(queryset, many=True).data))


class SubmitTaskView(AuthenticatedView):
    @extend_schema(request=WorkSerializer, responses=EmployerAssignmentSerializer)
    def post(self, request: Request, assignment_id: uuid.UUID) -> Response:
        return assignment_response(
            tasks.submit_task(
                authenticated_user(request).id,
                assignment_id,
                **validated(WorkSerializer(data=request.data)),
            )
        )


class ReviewTaskView(AuthenticatedView):
    @extend_schema(request=ReviewSerializer, responses=EmployerAssignmentSerializer)
    def post(self, request: Request, assignment_id: uuid.UUID) -> Response:
        return assignment_response(
            tasks.review_task(
                authenticated_user(request).id,
                assignment_id,
                **validated(ReviewSerializer(data=request.data)),
            )
        )


class OfferSkillView(AuthenticatedView):
    @extend_schema(request=OfferInput, responses=EmployerAssignmentSerializer)
    def post(self, request: Request, assignment_id: uuid.UUID) -> Response:
        return assignment_response(
            tasks.offer_skill(
                authenticated_user(request).id,
                assignment_id,
                **validated(OfferInput(data=request.data)),
            )
        )


class DecideOfferView(AuthenticatedView):
    @extend_schema(request=DecisionInput, responses=EmployerAssignmentSerializer)
    def post(self, request: Request, assignment_id: uuid.UUID, offer_id: uuid.UUID) -> Response:
        return assignment_response(
            tasks.decide_offer(
                authenticated_user(request).id,
                assignment_id,
                offer_id,
                **validated(DecisionInput(data=request.data)),
            )
        )


class WithdrawOfferView(AuthenticatedView):
    @extend_schema(request=RevocationSerializer, responses=EmployerAssignmentSerializer)
    def post(self, request: Request, assignment_id: uuid.UUID, offer_id: uuid.UUID) -> Response:
        return assignment_response(
            tasks.withdraw_offer(
                authenticated_user(request).id,
                assignment_id,
                offer_id,
                **validated(RevocationSerializer(data=request.data)),
            )
        )


class AssignmentDetailView(AuthenticatedView):
    @extend_schema(responses=EmployerAssignmentSerializer)
    def get(self, request: Request, assignment_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        company_scope = tasks.company_tasks(actor).values("id")
        assignment = (
            EmployerAssignment.objects.filter(
                Q(candidate_id=actor)
                | (Q(task_id__in=company_scope) & ~Q(state=EmployerAssignment.State.CLOSED)),
                id=assignment_id,
            )
            .select_related("task", "submission")
            .prefetch_related("offers")
            .first()
        )
        if assignment is None:
            raise NotFound()
        return assignment_response(assignment)
