from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION audit_entry_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Audit entries are append-only' USING ERRCODE = '23514';
            END;
            $$;
            CREATE TRIGGER audit_entry_frozen BEFORE UPDATE OR DELETE ON audit_auditentry
            FOR EACH ROW EXECUTE FUNCTION audit_entry_append_only();
            """,
            "DROP TRIGGER audit_entry_frozen ON audit_auditentry;"
            "DROP FUNCTION audit_entry_append_only();",
        ),
    ]
