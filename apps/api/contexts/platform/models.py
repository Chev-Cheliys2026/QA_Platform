from django.db import models


class LessonCompletion(models.Model):
    class Lesson(models.TextChoices):
        REQUIREMENTS = "requirements"
        TEST_CASES = "test-cases"
        BUG_REPORTS = "bug-reports"
        HTTP_REQUEST = "http-request"

    user_id = models.UUIDField()
    lesson = models.CharField(max_length=24, choices=Lesson.choices)
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user_id", "lesson"], name="platform_unique_lesson")
        ]


class LearningPoint(models.Model):
    class Event(models.TextChoices):
        LESSON = "lesson", "Lesson"
        REPORT = "report", "Accepted report"
        PLATFORM_EVIDENCE = "platform_evidence", "Platform evidence"

    user_id = models.UUIDField()
    event = models.CharField(max_length=24, choices=Event.choices)
    source_key = models.CharField(max_length=80)
    source_ref = models.CharField(max_length=80)
    source_label = models.CharField(max_length=80)
    points = models.PositiveIntegerField()
    earned_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user_id", "event", "source_key"], name="platform_unique_point_source"
            )
        ]
        indexes = [
            models.Index(fields=["user_id", "-earned_at", "-id"], name="platform_point_history")
        ]


class TrainerAttempt(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    user_id = models.UUIDField()
    request_key = models.UUIDField()
    scenario = models.CharField(max_length=24)
    version = models.PositiveSmallIntegerField()
    variant = models.PositiveSmallIntegerField()
    choice = models.CharField(max_length=24, blank=True)
    accepted = models.BooleanField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user_id", "request_key"], name="platform_trainer_unique_request"
            ),
        ]
        indexes = [
            models.Index(fields=["user_id", "-created_at", "-id"], name="platform_trainer_history"),
        ]
