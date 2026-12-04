from django.db import migrations

CHECK = """
CREATE OR REPLACE FUNCTION evd_validate_issuance() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM assessments_assessment a
        JOIN assessments_assessmentscore sc ON sc.id = a.score_id
        JOIN assessments_submissionversion v ON v.id = a.version_id
        JOIN assessments_submission s ON s.id = v.submission_id
        JOIN labs_labtemplateversion lv ON lv.id = s.template_version_id
        WHERE a.id = NEW.assessment_id AND a.verdict = 'pass' AND a.gate_reproduced
        AND s.owner_id = NEW.subject_id AND s.template_version_id = NEW.template_version_id
        AND s.rubric_id = NEW.rubric_version AND sc.total = NEW.score
        AND NEW.skill_slug = {skill} AND NEW.source = 'independent_review'
    ) THEN
        RAISE EXCEPTION 'Evidence requires a passing assessment' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("evidence", "0002_integrity"),
        ("labs", "0002_labtemplateversion_skill_slug"),
    ]
    operations = [
        migrations.RunSQL(
            CHECK.format(skill="lv.skill_slug"),
            CHECK.format(skill="'bug-reporting'"),
        ),
    ]
