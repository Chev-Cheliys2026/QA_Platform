from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("assessments", "0002_integrity")]

    operations = [
        migrations.AddField(
            model_name="rubricversion",
            name="is_published",
            field=models.BooleanField(default=False),
        ),
        migrations.RunSQL(
            """
            DROP TRIGGER asm_immutable ON assessments_rubricversion;
            CREATE FUNCTION asm_freeze_rubric_content() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE'
                   OR NEW.code IS DISTINCT FROM OLD.code
                   OR NEW.weights IS DISTINCT FROM OLD.weights THEN
                    RAISE EXCEPTION 'Rubric content is versioned' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END;
            $$;
            CREATE TRIGGER asm_rubric_content_frozen BEFORE UPDATE OR DELETE
            ON assessments_rubricversion FOR EACH ROW EXECUTE FUNCTION asm_freeze_rubric_content();
            UPDATE assessments_rubricversion SET is_published = TRUE WHERE code = 'bug-report-v1';
            """,
            """
            DROP TRIGGER asm_rubric_content_frozen ON assessments_rubricversion;
            DROP FUNCTION asm_freeze_rubric_content();
            CREATE TRIGGER asm_immutable BEFORE UPDATE OR DELETE ON assessments_rubricversion
            FOR EACH ROW EXECUTE FUNCTION asm_prevent_update();
            """,
        ),
        migrations.AddConstraint(
            model_name="rubricversion",
            constraint=models.UniqueConstraint(
                condition=models.Q(is_published=True),
                fields=("is_published",),
                name="asm_one_active_rubric",
            ),
        ),
    ]
