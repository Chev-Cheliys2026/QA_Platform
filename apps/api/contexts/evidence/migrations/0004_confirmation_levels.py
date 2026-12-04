import hashlib
import hmac
import json
from datetime import UTC
from importlib import import_module

from django.db import migrations, models

LEVELS = [("beginner", "Beginner"), ("intermediate", "Intermediate"), ("advanced", "Advanced")]
ISSUANCE_SQL = import_module("contexts.evidence.migrations.0003_lab_skill_issuance").CHECK


def digest(record, version):
    payload = {
        "version": version,
        "id": str(record.id),
        "assessment": str(record.assessment_id),
        "subject": str(record.subject_id),
        "skill": record.skill_slug,
        "template_version": str(record.template_version_id),
        "rubric_version": record.rubric_version,
        "issuer": record.issuer,
        "score": record.score,
        "issued_at": record.issued_at.astimezone(UTC).isoformat(),
        "valid_until": record.valid_until.astimezone(UTC).isoformat(),
        "source": record.source,
    }
    if version == 2:
        payload.update(
            confirmed_level=record.confirmed_level,
            issuer_type=record.issuer_type,
            issuer_organization=str(record.issuer_organization)
            if record.issuer_organization
            else None,
        )
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def migrate_records(apps, schema_editor, *, forward):
    evidence = apps.get_model("evidence", "Evidence")
    versions = apps.get_model("labs", "LabTemplateVersion")
    alias = schema_editor.connection.alias
    difficulties = (
        dict(versions.objects.using(alias).values_list("id", "difficulty")) if forward else {}
    )
    records = evidence.objects.using(alias)
    schema_editor.execute("ALTER TABLE evidence_evidence DISABLE TRIGGER evd_immutable")
    # On failure PostgreSQL rolls back the data and the trigger change together.
    for record in records.iterator(chunk_size=1000):
        valid = hmac.compare_digest(record.integrity_hash, digest(record, 1 if forward else 2))
        updates = {}
        if forward:
            record.confirmed_level = difficulties[record.template_version_id]
            updates["confirmed_level"] = record.confirmed_level
        if valid:
            updates["integrity_hash"] = digest(record, 2 if forward else 1)
        if updates:
            records.filter(pk=record.pk).update(**updates)
    schema_editor.execute("ALTER TABLE evidence_evidence ENABLE TRIGGER evd_immutable")


def backfill(apps, schema_editor):
    migrate_records(apps, schema_editor, forward=True)


def reverse_hashes(apps, schema_editor):
    migrate_records(apps, schema_editor, forward=False)


class Migration(migrations.Migration):
    dependencies = [
        ("evidence", "0003_lab_skill_issuance"),
        ("labs", "0003_labtemplateversion_difficulty"),
    ]
    operations = [
        migrations.AddField(
            model_name="evidence",
            name="confirmed_level",
            field=models.CharField(choices=LEVELS, default="beginner", max_length=16),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="evidence",
            name="issuer_type",
            field=models.CharField(
                choices=[("platform", "Platform"), ("employer", "Employer")],
                default="platform",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="evidence",
            name="issuer_organization",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.RunPython(backfill, reverse_hashes),
        migrations.AddConstraint(
            model_name="evidence",
            constraint=models.CheckConstraint(
                condition=models.Q(confirmed_level__in=["beginner", "intermediate", "advanced"]),
                name="evd_confirmed_level",
            ),
        ),
        migrations.AddConstraint(
            model_name="evidence",
            constraint=models.CheckConstraint(
                condition=models.Q(issuer_type="platform", issuer_organization__isnull=True)
                | models.Q(issuer_type="employer", issuer_organization__isnull=False),
                name="evd_issuer_organization",
            ),
        ),
        migrations.RunSQL(
            ISSUANCE_SQL.format(skill="lv.skill_slug").replace(
                "AND NEW.source", "AND NEW.issuer_type = 'platform' AND NEW.source"
            ),
            ISSUANCE_SQL.format(skill="lv.skill_slug"),
        ),
    ]
