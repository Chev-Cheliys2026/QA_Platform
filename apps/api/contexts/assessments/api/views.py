import uuid
from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import APIException
from rest_framework.request import Request
from rest_framework.response import Response

from contexts.assessments.api.serializers import (
    AppealSerializer,
    AssignmentSerializer,
    AssignSerializer,
    CreatedSubmissionSerializer,
    FinalizeSerializer,
    QueueItemSerializer,
    ReportHistoryCursorSerializer,
    ReportHistorySerializer,
    ReportSerializer,
    ReportVersionSerializer,
    ReportVersionSummarySerializer,
    ScoreSerializer,
    StaffQueueItemSerializer,
    SubmissionSerializer,
    SubmitSerializer,
)
from contexts.assessments.errors import AssessmentError
from contexts.assessments.models import Appeal, AssessmentScore, Submission, SubmissionVersion
from contexts.assessments.policies import may_review
from contexts.assessments.rubric import score_band
from contexts.assessments.selectors import (
    owner_reports,
    report_version_history,
    reviewer_queue,
    staff_queue,
    supports_guided_revision,
)
from contexts.assessments.services import (
    appeal_report,
    assign_review,
    attempt_limits,
    create_submission,
    current_assessment,
    current_version,
    edit_submission,
    finalize_review,
    owned_submission,
    require_staff,
    score_review,
    submit_report,
)
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from platform_api.problems import problem
from platform_api.responses import privacy_headers


def report_response(
    report: Submission, version: SubmissionVersion | None = None
) -> dict[str, object]:
    version = version or current_version(report)
    assessment = current_assessment(report)
    remaining, next_attempt = attempt_limits(report.owner_id)
    result = None
    revision_feedback = None
    revision_guidance = None
    if assessment and assessment.version_id == version.pk:
        score = assessment.score
        result = {
            "band": score_band(score.total) if assessment.verdict == "pass" else assessment.verdict,
            "total": score.total,
            "criteria": score.criteria,
            "notes": score.notes,
            "reproduced": assessment.gate_reproduced,
        }
    elif assessment and report.state == "needs_revision":
        revision_feedback = assessment.score.notes
    if assessment and report.state == "needs_revision" and assessment.revision_criterion:
        revision_guidance = {
            "criterion": assessment.revision_criterion,
            "reviewed_version": assessment.version.number,
            "notes": assessment.score.notes,
        }
    return {
        "id": report.id,
        "state": report.state,
        "version": version.number,
        "report": version.payload,
        "rubric": report.rubric_id,
        "attempt_remaining": remaining,
        "next_attempt_at": next_attempt,
        "result": result,
        "revision_feedback": revision_feedback,
        "revision_guidance": revision_guidance,
        "can_appeal": result is not None
        and report.state in ("needs_revision", "finalized")
        and not Appeal.objects.filter(submission=report).exists(),
    }


def validate(serializer: Any) -> Any:
    if not serializer.is_valid():
        raise AssessmentError("validation_failed", 422)
    return serializer.validated_data


class AssessmentView(AuthenticatedView):
    def handle_exception(self, exc: Exception) -> Response:
        if isinstance(exc, AssessmentError):
            return privacy_headers(
                problem(self.request, code=exc.code, status_code=exc.status, detail=exc.code)
            )
        if isinstance(exc, APIException):
            return privacy_headers(super().handle_exception(exc))
        return super().handle_exception(exc)


class SessionReportsView(AssessmentView):
    @extend_schema(responses=SubmissionSerializer(many=True))
    def get(self, request: Request, session_id: uuid.UUID) -> Response:
        from contexts.labs.services import get_owned_report_build

        actor = authenticated_user(request).id
        if get_owned_report_build(session_id, actor) is None:
            raise AssessmentError("not_found", 404)
        reports = [report_response(report) for report in owner_reports(actor, session_id)]
        return privacy_headers(Response(SubmissionSerializer(reports, many=True).data))

    @extend_schema(
        request=ReportSerializer,
        responses={201: CreatedSubmissionSerializer},
        parameters=[
            OpenApiParameter("Idempotency-Key", uuid.UUID, OpenApiParameter.HEADER, required=True)
        ],
    )
    def post(self, request: Request, session_id: uuid.UUID) -> Response:
        try:
            key = uuid.UUID(request.headers.get("Idempotency-Key", ""))
        except ValueError as exc:
            raise AssessmentError("validation_failed", 422) from exc
        actor = authenticated_user(request).id
        data = validate(ReportSerializer(data=request.data))
        report, version = create_submission(actor, session_id, key, data)
        # Keep the create response stable across retries, even after later transitions.
        response = {
            "id": report.id,
            "version": version.number,
            "report": version.payload,
            "state": "draft",
            "rubric": report.rubric_id,
        }
        return privacy_headers(Response(response, status=201))


class MyReportsView(AssessmentView):
    @extend_schema(responses=SubmissionSerializer(many=True))
    def get(self, request: Request) -> Response:
        actor = authenticated_user(request).id
        reports = Submission.objects.filter(owner_id=actor).order_by("-created_at")[:50]
        return privacy_headers(
            Response(
                SubmissionSerializer(
                    [report_response(report) for report in reports], many=True
                ).data
            )
        )


class SubmissionView(AssessmentView):
    def versioned_response(self, report: Submission) -> Response:
        data = SubmissionSerializer(report_response(report)).data
        response = privacy_headers(Response(data))
        response["ETag"] = f'"{data["version"]}"'
        return response

    @extend_schema(responses=SubmissionSerializer)
    def get(self, request: Request, report_id: uuid.UUID) -> Response:
        report = owned_submission(authenticated_user(request).id, report_id)
        return self.versioned_response(report)

    @extend_schema(
        request=ReportSerializer,
        responses=SubmissionSerializer,
        parameters=[
            OpenApiParameter("If-Match", str, OpenApiParameter.HEADER, required=True),
        ],
    )
    def patch(self, request: Request, report_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        owned_submission(actor, report_id)
        data = validate(ReportSerializer(data=request.data, partial=True))
        raw_version = request.headers.get("If-Match", "")
        try:
            version = int(raw_version.removeprefix('"').removesuffix('"'))
        except ValueError as exc:
            raise AssessmentError("validation_failed", 422) from exc
        report = edit_submission(actor, report_id, data, version)
        return self.versioned_response(report)


class OwnedReportHistoryView(AssessmentView):
    def history(self, request: Request, report_id: uuid.UUID) -> QuerySet[SubmissionVersion]:
        report = owned_submission(authenticated_user(request).id, report_id)
        if not supports_guided_revision(report.build):
            raise AssessmentError("not_found", 404)
        return report_version_history(report)


class ReportVersionsView(OwnedReportHistoryView):
    @extend_schema(
        operation_id="submissions_versions_list",
        parameters=[ReportHistoryCursorSerializer],
        responses=ReportHistorySerializer,
    )
    def get(self, request: Request, report_id: uuid.UUID) -> Response:
        history = self.history(request, report_id)
        cursor = validate(ReportHistoryCursorSerializer(data=request.query_params))
        if "before" in cursor:
            history = history.filter(number__lt=cursor["before"])
        fields = tuple(ReportVersionSummarySerializer().fields)
        page_size = 20
        rows = list(history.values(*fields)[: page_size + 1])
        versions = rows[:page_size]
        return privacy_headers(
            Response(
                ReportHistorySerializer(
                    {
                        "versions": versions,
                        "next_before": versions[-1]["number"] if len(rows) > page_size else None,
                    }
                ).data
            )
        )


class ReportVersionView(OwnedReportHistoryView):
    @extend_schema(operation_id="submissions_version_retrieve", responses=ReportVersionSerializer)
    def get(self, request: Request, report_id: uuid.UUID, number: int) -> Response:
        history = self.history(request, report_id)
        if not 1 <= number <= 2_147_483_647:
            raise AssessmentError("not_found", 404)
        version = history.filter(number=number).first()
        if version is None:
            raise AssessmentError("not_found", 404)
        return privacy_headers(Response(ReportVersionSerializer(version).data))


class SubmitView(AssessmentView):
    @extend_schema(request=SubmitSerializer, responses=SubmissionSerializer)
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        owned_submission(actor, report_id)
        data = validate(SubmitSerializer(data=request.data))
        report = submit_report(actor, report_id, data["version"])
        return privacy_headers(Response(SubmissionSerializer(report_response(report)).data))


class AppealView(AssessmentView):
    @extend_schema(request=AppealSerializer, responses=SubmissionSerializer)
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        owned_submission(actor, report_id)
        data = validate(AppealSerializer(data=request.data))
        report = appeal_report(actor, report_id, data["reason"])
        return privacy_headers(Response(SubmissionSerializer(report_response(report)).data))


class AdminQueueView(AssessmentView):
    @extend_schema(responses=StaffQueueItemSerializer(many=True))
    def get(self, request: Request) -> Response:
        require_staff(authenticated_user(request).id)
        return privacy_headers(
            Response(StaffQueueItemSerializer(staff_queue()[:100], many=True).data)
        )


class AssignView(AssessmentView):
    @extend_schema(request=AssignSerializer, responses={201: AssignmentSerializer})
    def post(self, request: Request, report_id: uuid.UUID) -> Response:
        actor = authenticated_user(request).id
        require_staff(actor)
        data = validate(AssignSerializer(data=request.data))
        assignment = assign_review(actor, report_id, data["reviewer_id"])
        return privacy_headers(Response(AssignmentSerializer(assignment).data, status=201))


class QueueView(AssessmentView):
    @extend_schema(responses=QueueItemSerializer(many=True))
    def get(self, request: Request) -> Response:
        actor = authenticated_user(request).id
        items = []
        for assignment in reviewer_queue(actor)[:100]:
            if not may_review(assignment, actor):
                continue
            version = assignment.version
            similarity = getattr(version, "similarity", None)
            suggested = AssessmentScore.objects.get(version=version, assignment=None)
            items.append(
                {
                    "id": assignment.id,
                    "stage": assignment.stage,
                    "report": version.payload,
                    "rubric": version.submission.rubric_id,
                    "weights": version.submission.rubric.weights,
                    "suggested_score": suggested.total,
                    "trace_supported": version.reproductioncheck.supported,
                    "similarity": (
                        {
                            "report_id": similarity.matched_version.submission_id,
                            "score": similarity.score,
                        }
                        if similarity
                        else None
                    ),
                    "scored": hasattr(assignment, "assessmentscore"),
                    "appeal_reason": (
                        Appeal.objects.get(submission=version.submission).reason
                        if assignment.stage == "appeal"
                        else None
                    ),
                }
            )
        return privacy_headers(Response(QueueItemSerializer(items, many=True).data))


class ScoreView(AssessmentView):
    @extend_schema(request=ScoreSerializer, responses={204: None})
    def post(self, request: Request, assignment_id: uuid.UUID) -> Response:
        data = validate(ScoreSerializer(data=request.data))
        score_review(authenticated_user(request).id, assignment_id, data["criteria"], data["notes"])
        return privacy_headers(Response(status=204))


class FinalizeView(AssessmentView):
    @extend_schema(request=FinalizeSerializer, responses={204: None})
    def post(self, request: Request, assignment_id: uuid.UUID) -> Response:
        data = validate(FinalizeSerializer(data=request.data))
        finalize_review(
            authenticated_user(request).id,
            assignment_id,
            data["confirmed"],
            data["return_for_revision"],
            data.get("revision_criterion"),
        )
        return privacy_headers(Response(status=204))
