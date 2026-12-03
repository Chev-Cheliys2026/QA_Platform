import uuid

from django.db import models
from django.utils import timezone


class Job(models.Model):
    class State(models.TextChoices):
        DRAFT = "draft"
        PENDING = "pending_review"
        PUBLISHED = "published"
        PAUSED = "paused"
        CLOSED = "closed"
        REJECTED = "rejected"
        EXPIRED = "expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization_id = models.UUIDField(db_index=True)
    state = models.CharField(max_length=20, choices=State.choices, default=State.DRAFT)
    revision = models.PositiveIntegerField(default=1)
    content = models.JSONField()
    closes_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["state", "closes_at"])]


class JobChange(models.Model):
    job = models.ForeignKey(Job, on_delete=models.PROTECT)
    revision = models.PositiveIntegerField()
    actor_user_id = models.UUIDField()
    state = models.CharField(max_length=20, choices=Job.State.choices)
    content = models.JSONField()
    reason = models.SlugField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["job", "revision"], name="jobs_unique_change_revision"),
        ]


class Application(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted"
        SCREENING = "screening"
        SHORTLISTED = "shortlisted"
        ASSESSMENT = "assessment"
        INTERVIEW = "interview"
        OFFER = "offer"
        HIRED = "hired"
        REJECTED = "rejected"
        WITHDRAWN = "withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    job = models.ForeignKey(Job, on_delete=models.PROTECT)
    candidate_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED)
    version = models.PositiveIntegerField(default=1)
    job_revision = models.PositiveIntegerField()
    job_title = models.CharField(max_length=160)
    cover_letter = models.TextField(blank=True)
    sharing_consent_at = models.DateTimeField()
    profile_snapshot = models.JSONField()
    evidence_snapshot = models.JSONField()
    request_key = models.UUIDField()
    request_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["candidate_id", "request_key"], name="jobs_unique_application_request"
            ),
            models.UniqueConstraint(
                fields=["candidate_id", "job"],
                condition=~models.Q(status__in=["hired", "rejected", "withdrawn"]),
                name="jobs_unique_active_application",
            ),
        ]


class ApplicationEvent(models.Model):
    application = models.ForeignKey(Application, on_delete=models.PROTECT, related_name="events")
    version = models.PositiveIntegerField()
    status = models.CharField(max_length=16, choices=Application.Status.choices)
    actor_user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["application", "version"], name="jobs_unique_application_event_version"
            ),
        ]


class ContactRequest(models.Model):
    class Decision(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"
        REVOKED = "revoked", "Revoked"

    application = models.OneToOneField(
        Application, on_delete=models.PROTECT, related_name="contact_request"
    )
    requested_by = models.UUIDField()
    decision = models.CharField(max_length=12, choices=Decision.choices, default=Decision.PENDING)
    grant_id = models.UUIDField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)


class JobAccess(models.Model):
    class Role(models.TextChoices):
        RECRUITER = "recruiter", "Recruiter"
        QA_LEAD = "qa_lead", "QA Lead"
        OBSERVER = "observer", "Observer"

    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="access_assignments")
    user_id = models.UUIDField()
    role = models.CharField(max_length=16, choices=Role.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["job", "user_id"], name="jobs_unique_job_access"),
            models.CheckConstraint(
                condition=models.Q(role__in=["recruiter", "qa_lead", "observer"]),
                name="jobs_valid_job_access_role",
            ),
        ]


class EmployerTask(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization_id = models.UUIDField(db_index=True)
    organization_label = models.CharField(max_length=160)
    job = models.ForeignKey(Job, on_delete=models.PROTECT, null=True)
    application = models.ForeignKey(Application, on_delete=models.PROTECT, null=True)
    created_by = models.UUIDField()
    request_key = models.UUIDField()
    title = models.CharField(max_length=160)
    description = models.TextField()
    criteria = models.TextField()
    skills = models.JSONField()
    deadline = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["created_by", "request_key"], name="jobs_unique_task_request"
            )
        ]


class EmployerAssignment(models.Model):
    class State(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        SUBMITTED = "submitted", "Submitted"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        CLOSED = "closed", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    task = models.ForeignKey(EmployerTask, on_delete=models.PROTECT, related_name="assignments")
    candidate_id = models.UUIDField(db_index=True)
    assigned_by = models.UUIDField()
    state = models.CharField(max_length=12, choices=State.choices, default=State.ASSIGNED)
    reviewer_id = models.UUIDField(null=True)
    feedback = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["task", "candidate_id"], name="jobs_unique_task_candidate"
            )
        ]


class EmployerSubmission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    assignment = models.OneToOneField(
        EmployerAssignment, on_delete=models.PROTECT, related_name="submission"
    )
    work = models.TextField()
    submitted_at = models.DateTimeField(default=timezone.now)


class EmployerOffer(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    assignment = models.ForeignKey(
        EmployerAssignment, on_delete=models.PROTECT, related_name="offers"
    )
    skill_slug = models.SlugField(max_length=80)
    level = models.CharField(max_length=16)
    offered_by = models.UUIDField()
    state = models.CharField(max_length=12, choices=State.choices, default=State.PENDING)
    offered_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["assignment", "skill_slug"], name="jobs_unique_assignment_offer"
            )
        ]
