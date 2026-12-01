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
