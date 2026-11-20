from django.db import migrations

IMMUTABLE = (
    "rubricversion",
    "submissionversion",
    "reproductioncheck",
    "reviewassignment",
    "assessmentscore",
    "assessment",
    "appeal",
)

CREATE = """
CREATE FUNCTION asm_prevent_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Assessment history is immutable' USING ERRCODE = '23514';
END;
$$;

CREATE FUNCTION asm_validate_assignment() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM assessments_submissionversion v
        JOIN assessments_submission s ON s.id = v.submission_id
        WHERE v.id = NEW.version_id AND s.owner_id = NEW.reviewer_id
    ) THEN
        RAISE EXCEPTION 'Self-review is forbidden' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER asm_no_self_review BEFORE INSERT ON assessments_reviewassignment
FOR EACH ROW EXECUTE FUNCTION asm_validate_assignment();

CREATE FUNCTION asm_validate_decision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM assessments_assessmentscore sc
        JOIN assessments_reviewassignment a ON a.id = sc.assignment_id
        JOIN assessments_reproductioncheck r ON r.version_id = a.version_id
        WHERE sc.id = NEW.score_id AND sc.version_id = NEW.version_id
        AND a.version_id = NEW.version_id AND (NOT NEW.gate_reproduced OR r.supported)
        AND ((NEW.supersedes_id IS NULL AND a.stage IN ('first', 'second')) OR
             (a.stage = 'appeal' AND EXISTS (
                 SELECT 1 FROM assessments_assessment prior
                 JOIN assessments_appeal ap ON ap.assessment_id = prior.id
                 WHERE prior.id = NEW.supersedes_id AND prior.version_id = NEW.version_id
             )))
    ) THEN
        RAISE EXCEPTION 'Invalid provenance for final assessment' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER asm_decision_provenance BEFORE INSERT ON assessments_assessment
FOR EACH ROW EXECUTE FUNCTION asm_validate_decision();
"""

FREEZE = """
CREATE TRIGGER asm_immutable BEFORE UPDATE OR DELETE ON assessments_{table}
FOR EACH ROW EXECUTE FUNCTION asm_prevent_update();
"""


def seed_rubric(apps, schema_editor):
    apps.get_model("assessments", "RubricVersion").objects.get_or_create(
        code="bug-report-v1",
        defaults={
            "weights": {
                "reproduction": 25,
                "expected_actual": 20,
                "evidence": 15,
                "impact": 15,
                "environment": 10,
                "structure": 10,
                "professionalism": 5,
            }
        },
    )


class Migration(migrations.Migration):
    dependencies = [("assessments", "0001_initial")]
    operations = [
        migrations.RunPython(seed_rubric, migrations.RunPython.noop),
        migrations.RunSQL(
            CREATE + "".join(FREEZE.format(table=table) for table in IMMUTABLE),
            "".join(f"DROP TRIGGER asm_immutable ON assessments_{table};" for table in IMMUTABLE)
            + "DROP TRIGGER asm_decision_provenance ON assessments_assessment;"
            + "DROP TRIGGER asm_no_self_review ON assessments_reviewassignment;"
            + "DROP FUNCTION asm_validate_decision(), asm_validate_assignment(), "
            "asm_prevent_update();",
        ),
    ]
