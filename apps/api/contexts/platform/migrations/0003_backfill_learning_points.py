import hmac
from importlib import import_module

from django.conf import settings
from django.db import migrations

evidence_digest = import_module("contexts.evidence.migrations.0004_confirmation_levels").digest


def backfill(apps, schema_editor):
    alias = schema_editor.connection.alias
    point = apps.get_model("qa_platform", "LearningPoint")
    lesson = apps.get_model("qa_platform", "LessonCompletion")
    user = apps.get_model("identity", "User")
    assessment = apps.get_model("assessments", "Assessment")
    lab_version = apps.get_model("labs", "LabTemplateVersion")
    evidence = apps.get_model("evidence", "Evidence")
    active_users = user.objects.using(alias).filter(is_active=True).values("pk")
    versions = {
        row[0]: row[1:]
        for row in lab_version.objects.using(alias).values_list(
            "pk", "template_id", "template__slug", "difficulty"
        )
    }
    batch = []

    def queue(**values):
        batch.append(point(**values))
        if len(batch) == 300:
            point.objects.using(alias).bulk_create(batch, ignore_conflicts=True)
            batch.clear()

    for row in (
        lesson.objects.using(alias)
        .filter(user_id__in=active_users)
        .order_by("completed_at", "id")
        .iterator(chunk_size=300)
    ):
        queue(
            user_id=row.user_id,
            event="lesson",
            source_key=row.lesson,
            source_ref=str(row.pk),
            source_label=row.lesson,
            points=settings.LEARNING_LESSON_POINTS,
            earned_at=row.completed_at,
        )

    for row in (
        assessment.objects.using(alias)
        .filter(
            verdict="pass", gate_reproduced=True, version__submission__owner_id__in=active_users
        )
        .select_related("version__submission")
        .order_by("finalized_at", "id")
        .iterator(chunk_size=300)
    ):
        report = row.version.submission
        version = versions.get(report.template_version_id)
        if version is None:
            continue
        template, slug, difficulty = version
        queue(
            user_id=report.owner_id,
            event="report",
            source_key=str(template),
            source_ref=str(row.pk),
            source_label=slug,
            points=settings.LEARNING_REPORT_POINTS[difficulty],
            earned_at=row.finalized_at,
        )

    for row in (
        evidence.objects.using(alias)
        .filter(issuer_type="platform", subject_id__in=active_users)
        .order_by("issued_at", "id")
        .iterator(chunk_size=300)
    ):
        version = versions.get(row.template_version_id)
        if version is None or not hmac.compare_digest(row.integrity_hash, evidence_digest(row, 2)):
            continue
        template, slug, difficulty = version
        queue(
            user_id=row.subject_id,
            event="platform_evidence",
            source_key=str(template),
            source_ref=str(row.pk),
            source_label=slug,
            points=settings.LEARNING_EVIDENCE_POINTS[difficulty],
            earned_at=row.issued_at,
        )

    if batch:
        point.objects.using(alias).bulk_create(batch, ignore_conflicts=True)


def unfill(apps, schema_editor):
    point = apps.get_model("qa_platform", "LearningPoint")
    point.objects.using(schema_editor.connection.alias).all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("qa_platform", "0002_learningpoint"),
        ("identity", "0003_datadeletionrequest_access_closed_at"),
        ("assessments", "0004_report_similarity"),
        ("evidence", "0004_confirmation_levels"),
        ("labs", "0004_labtemplateversion_unlock_rule"),
    ]
    operations = [migrations.RunPython(backfill, reverse_code=unfill)]
