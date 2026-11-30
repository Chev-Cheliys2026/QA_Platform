\set ON_ERROR_STOP on
CREATE ROLE qa_uz_audit_ci_runtime LOGIN;
\set runtime_role qa_uz_audit_ci_runtime
\ir audit_permissions.sql
\ir audit_permissions.sql

BEGIN;
SET LOCAL ROLE qa_uz_audit_ci_runtime;
INSERT INTO public.audit_auditentry (id, actor_id, action, target_type, target_id, reason, created_at)
VALUES (
    '88c59173-c5be-4aa4-ad1e-43e96635fb94', '4edf7b21-c580-434d-baf4-85fdcbdfca83',
    'audit_probe', 'test', 'synthetic', 'ci', now()
);
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.audit_auditentry WHERE id = '88c59173-c5be-4aa4-ad1e-43e96635fb94'
    ) THEN
        RAISE EXCEPTION 'Runtime must be able to read its new audit entry';
    END IF;

    BEGIN
        UPDATE public.audit_auditentry SET reason = 'changed' WHERE target_id = 'synthetic';
        RAISE EXCEPTION 'Runtime could update audit';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        DELETE FROM public.audit_auditentry WHERE target_id = 'synthetic';
        RAISE EXCEPTION 'Runtime could delete audit';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        TRUNCATE public.audit_auditentry;
        RAISE EXCEPTION 'Runtime could truncate audit';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        ALTER TABLE public.audit_auditentry DISABLE TRIGGER audit_entry_frozen;
        RAISE EXCEPTION 'Runtime could disable audit trigger';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END $$;
ROLLBACK;

DROP OWNED BY qa_uz_audit_ci_runtime;
DROP ROLE qa_uz_audit_ci_runtime;
