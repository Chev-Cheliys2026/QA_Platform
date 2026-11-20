from django.db import migrations

TABLES = ("evidence", "evidencerevocation", "evidencevisibility")
FREEZE = """
CREATE TRIGGER evd_immutable BEFORE UPDATE OR DELETE ON evidence_{table}
FOR EACH ROW EXECUTE FUNCTION asm_prevent_update();
"""

CREATE = """
ALTER TABLE evidence_evidence ADD CONSTRAINT evd_assessment_reference
FOREIGN KEY (assessment_id) REFERENCES assessments_assessment (id);

CREATE FUNCTION evd_validate_issuance() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM assessments_assessment a
        JOIN assessments_assessmentscore sc ON sc.id = a.score_id
        JOIN assessments_submissionversion v ON v.id = a.version_id
        JOIN assessments_submission s ON s.id = v.submission_id
        WHERE a.id = NEW.assessment_id AND a.verdict = 'pass' AND a.gate_reproduced
        AND s.owner_id = NEW.subject_id AND s.template_version_id = NEW.template_version_id
        AND s.rubric_id = NEW.rubric_version AND sc.total = NEW.score
        AND NEW.skill_slug = 'bug-reporting' AND NEW.source = 'independent_review'
    ) THEN
        RAISE EXCEPTION 'Evidence requires a passing assessment' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER evd_passing_assessment BEFORE INSERT ON evidence_evidence
FOR EACH ROW EXECUTE FUNCTION evd_validate_issuance();
"""


class Migration(migrations.Migration):
    dependencies = [("assessments", "0002_integrity"), ("evidence", "0001_initial")]
    operations = [
        migrations.RunSQL(
            CREATE + "".join(FREEZE.format(table=table) for table in TABLES),
            "".join(f"DROP TRIGGER evd_immutable ON evidence_{table};" for table in TABLES)
            + "DROP TRIGGER evd_passing_assessment ON evidence_evidence;"
            + "DROP FUNCTION evd_validate_issuance();"
            + "ALTER TABLE evidence_evidence DROP CONSTRAINT evd_assessment_reference;",
        ),
    ]
