import uuid

from django.db import models
from django.db.models import Q


class RubricVersion(models.Model):
    code = models.CharField(max_length=32, primary_key=True)
    weights = models.JSONField()
    is_published = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["is_published"],
                condition=Q(is_published=True),
                name="asm_one_active_rubric",
            ),
        ]


class Submission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    owner_id = models.UUIDField()
    session_id = models.UUIDField()
    template_version_id = models.UUIDField()
    build = models.CharField(max_length=110)
    rubric = models.ForeignKey(RubricVersion, on_delete=models.PROTECT)
    state = models.CharField(max_length=24, default="draft")
    submitted_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["template_version_id"], name="asm_submission_lab_version")]


class SubmissionVersion(models.Model):
    submission = models.ForeignKey(Submission, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    payload = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["submission", "number"], name="asm_report_version")
        ]


class SubmissionRequest(models.Model):
    owner_id = models.UUIDField()
    key = models.UUIDField()
    digest = models.CharField(max_length=64)
    submission = models.ForeignKey(Submission, on_delete=models.PROTECT)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner_id", "key"], name="asm_submission_request")
        ]


class ReviewAssignment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    version = models.ForeignKey(SubmissionVersion, on_delete=models.PROTECT)
    reviewer_id = models.UUIDField()
    stage = models.CharField(max_length=12)
    assigned_by = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["version", "stage"], name="asm_review_stage"),
            models.UniqueConstraint(
                fields=["version", "reviewer_id"], name="asm_distinct_reviewer"
            ),
        ]


class AssessmentScore(models.Model):
    version = models.ForeignKey(SubmissionVersion, on_delete=models.PROTECT)
    assignment = models.OneToOneField(ReviewAssignment, null=True, on_delete=models.PROTECT)
    criteria = models.JSONField()
    total = models.PositiveSmallIntegerField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["version"], condition=Q(assignment=None), name="asm_auto_score"
            )
        ]


class Assessment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    version = models.ForeignKey(SubmissionVersion, on_delete=models.PROTECT)
    score = models.OneToOneField(AssessmentScore, on_delete=models.PROTECT)
    supersedes = models.OneToOneField("self", null=True, on_delete=models.PROTECT)
    verdict = models.CharField(max_length=16)
    revision_criterion = models.CharField(max_length=64, blank=True, default="")
    gate_reproduced = models.BooleanField()
    finalized_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["version"], condition=Q(supersedes=None), name="asm_initial_final"
            ),
            models.CheckConstraint(
                condition=~Q(verdict="pass") | Q(gate_reproduced=True),
                name="asm_pass_requires_trace",
            ),
        ]


class Appeal(models.Model):
    submission = models.OneToOneField(Submission, on_delete=models.PROTECT)
    assessment = models.OneToOneField(Assessment, on_delete=models.PROTECT)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class ReproductionCheck(models.Model):
    version = models.OneToOneField(SubmissionVersion, on_delete=models.PROTECT)
    supported = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)


class ReportSimilarity(models.Model):
    version = models.OneToOneField(
        SubmissionVersion, on_delete=models.PROTECT, related_name="similarity"
    )
    matched_version = models.ForeignKey(
        SubmissionVersion, on_delete=models.PROTECT, related_name="+"
    )
    score = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(score__lte=100) & ~Q(version=models.F("matched_version")),
                name="asm_similarity_valid",
            )
        ]
