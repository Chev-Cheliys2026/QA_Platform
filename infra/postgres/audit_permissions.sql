\set ON_ERROR_STOP on
BEGIN;

SELECT set_config('qa_uz.audit_runtime_role', :'runtime_role', true);

DO $$
DECLARE
    runtime_name name := current_setting('qa_uz.audit_runtime_role')::name;
    runtime_oid oid;
    owner_oid oid;
BEGIN
    SELECT oid INTO STRICT runtime_oid FROM pg_roles WHERE rolname = runtime_name AND rolcanlogin;
    SELECT relowner INTO STRICT owner_oid FROM pg_class
    WHERE oid = 'public.audit_auditentry'::regclass;

    IF EXISTS (
        SELECT 1
        FROM pg_roles
        WHERE pg_has_role(runtime_oid, oid, 'MEMBER')
          AND (rolsuper OR rolcreaterole OR rolreplication)
    ) OR pg_has_role(runtime_oid, owner_oid, 'MEMBER') OR EXISTS (
        SELECT 1 FROM pg_namespace
        WHERE nspname = 'public' AND pg_has_role(runtime_oid, nspowner, 'MEMBER')
    ) OR EXISTS (
        SELECT 1 FROM pg_database
        WHERE datname = current_database() AND pg_has_role(runtime_oid, datdba, 'MEMBER')
    ) THEN
        RAISE EXCEPTION 'Audit runtime must be a restricted login separate from database and table owners';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'qa_uz_audit_writer') THEN
        CREATE ROLE qa_uz_audit_writer NOLOGIN;
    END IF;
    IF EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'qa_uz_audit_writer'
          AND (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
    ) THEN
        RAISE EXCEPTION 'Audit writer role must be unprivileged and have NOLOGIN';
    END IF;

    REVOKE ALL ON TABLE public.audit_auditentry FROM PUBLIC, qa_uz_audit_writer;
    EXECUTE format('REVOKE ALL ON TABLE public.audit_auditentry FROM %I', runtime_name);
    GRANT USAGE ON SCHEMA public TO qa_uz_audit_writer;
    GRANT SELECT, INSERT ON TABLE public.audit_auditentry TO qa_uz_audit_writer;
    EXECUTE format('GRANT qa_uz_audit_writer TO %I WITH ADMIN FALSE, INHERIT TRUE, SET FALSE', runtime_name);

    IF NOT has_table_privilege(runtime_oid, 'public.audit_auditentry', 'SELECT')
       OR NOT has_table_privilege(runtime_oid, 'public.audit_auditentry', 'INSERT')
       OR EXISTS (
           SELECT 1 FROM pg_roles AS role
           WHERE pg_has_role(runtime_oid, role.oid, 'MEMBER')
             AND (
                 has_table_privilege(role.oid, 'public.audit_auditentry', 'UPDATE, DELETE, TRUNCATE, TRIGGER, MAINTAIN')
                 OR has_any_column_privilege(role.oid, 'public.audit_auditentry', 'UPDATE')
                 OR has_table_privilege(role.oid, 'public.audit_auditentry', 'INSERT WITH GRANT OPTION')
             )
       ) THEN
        RAISE EXCEPTION 'Unexpected effective audit privileges; check inherited grants';
    END IF;
END $$;

COMMIT;
