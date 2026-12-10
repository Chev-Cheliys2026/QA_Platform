import os
from pathlib import Path
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured

EVIDENCE_LEVEL_THRESHOLDS = {
    "beginner": int(os.getenv("EVIDENCE_BEGINNER_MIN_SCORE", "75")),
    "intermediate": int(os.getenv("EVIDENCE_INTERMEDIATE_MIN_SCORE", "85")),
    "advanced": int(os.getenv("EVIDENCE_ADVANCED_MIN_SCORE", "90")),
}
beginner, intermediate, advanced = EVIDENCE_LEVEL_THRESHOLDS.values()
if not 0 <= beginner <= intermediate <= advanced <= 100:
    raise ImproperlyConfigured("Evidence score thresholds must be ordered and within 0–100.")

REPORT_SIMILARITY_THRESHOLD = int(os.getenv("REPORT_SIMILARITY_THRESHOLD", "85"))
REPORT_SIMILARITY_SAME_DEFECT = int(os.getenv("REPORT_SIMILARITY_SAME_DEFECT", "92"))
REPORT_SIMILARITY_MIN_SHINGLES = int(os.getenv("REPORT_SIMILARITY_MIN_SHINGLES", "5"))
if not 0 < REPORT_SIMILARITY_THRESHOLD <= REPORT_SIMILARITY_SAME_DEFECT <= 100:
    raise ImproperlyConfigured("Report similarity thresholds must be ordered and within 1–100.")
if REPORT_SIMILARITY_MIN_SHINGLES < 1:
    raise ImproperlyConfigured("Report similarity requires at least one shingle.")

RECRUITING_EVIDENCE_EXPIRING_DAYS = int(os.getenv("RECRUITING_EVIDENCE_EXPIRING_DAYS", "30"))
RECRUITING_ISSUER_WINDOW_DAYS = int(os.getenv("RECRUITING_ISSUER_WINDOW_DAYS", "30"))
RECRUITING_ISSUER_MAX_CONFIRMATIONS = int(os.getenv("RECRUITING_ISSUER_MAX_CONFIRMATIONS", "100"))
if (
    RECRUITING_EVIDENCE_EXPIRING_DAYS < 1
    or RECRUITING_ISSUER_WINDOW_DAYS < 1
    or RECRUITING_ISSUER_MAX_CONFIRMATIONS < 1
):
    raise ImproperlyConfigured("Recruiting evidence settings must be positive.")

LEARNING_LEVEL_THRESHOLDS = (
    0,
    int(os.getenv("LEARNING_LEVEL_TWO_POINTS", "40")),
    int(os.getenv("LEARNING_LEVEL_THREE_POINTS", "100")),
)
LEARNING_LESSON_POINTS = int(os.getenv("LEARNING_LESSON_POINTS", "10"))
LEARNING_REPORT_POINTS = {
    "beginner": int(os.getenv("LEARNING_REPORT_BEGINNER_POINTS", "15")),
    "intermediate": int(os.getenv("LEARNING_REPORT_INTERMEDIATE_POINTS", "25")),
    "advanced": int(os.getenv("LEARNING_REPORT_ADVANCED_POINTS", "40")),
}
LEARNING_EVIDENCE_POINTS = {
    "beginner": int(os.getenv("LEARNING_EVIDENCE_BEGINNER_POINTS", "20")),
    "intermediate": int(os.getenv("LEARNING_EVIDENCE_INTERMEDIATE_POINTS", "35")),
    "advanced": int(os.getenv("LEARNING_EVIDENCE_ADVANCED_POINTS", "50")),
}
if (
    not 0 < LEARNING_LEVEL_THRESHOLDS[1] < LEARNING_LEVEL_THRESHOLDS[2]
    or min(
        LEARNING_LESSON_POINTS, *LEARNING_REPORT_POINTS.values(), *LEARNING_EVIDENCE_POINTS.values()
    )
    < 1
):
    raise ImproperlyConfigured(
        "Learning point awards and ascending level thresholds must be positive."
    )

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-development-only-key")
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
PX5_TRAINER_SANDBOX = os.getenv("PX5_TRAINER_SANDBOX", "false").lower() == "true"
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "rest_framework",
    "drf_spectacular",
    "contexts.identity.apps.IdentityConfig",
    "contexts.consent.apps.ConsentConfig",
    "contexts.orgs.apps.OrgsConfig",
    "contexts.jobs.apps.JobsConfig",
    "contexts.profiles.apps.ProfilesConfig",
    "contexts.skills.apps.SkillsConfig",
    "contexts.labs.apps.LabsConfig",
    "contexts.assessments",
    "contexts.evidence",
    "contexts.audit",
    "contexts.notifications.apps.NotificationsConfig",
    "contexts.platform.apps.PlatformConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "observability.middleware.TraceIdMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES: list[dict[str, object]] = []
WSGI_APPLICATION = "config.wsgi.application"


def database_config() -> dict[str, object]:
    raw_url = os.getenv("DATABASE_URL", "postgresql://qa_uz:qa_uz@localhost:5432/qa_uz")
    parsed = urlparse(raw_url)
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": parsed.path.lstrip("/"),
        "USER": parsed.username or "",
        "PASSWORD": parsed.password or "",
        "HOST": parsed.hostname or "",
        "PORT": parsed.port or 5432,
        "CONN_MAX_AGE": int(os.getenv("DATABASE_CONN_MAX_AGE", "60")),
    }


DATABASES = {"default": database_config()}

LANGUAGE_CODE = "uz-Latn-UZ"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "platform_api.exceptions.problem_exception_handler",
}

SPECTACULAR_SETTINGS = {
    "ENUM_NAME_OVERRIDES": {
        "JobLevelEnum": ["intern", "junior", "middle", "senior", "lead"],
        "ApplicationStatusEnum": [
            "submitted",
            "screening",
            "shortlisted",
            "assessment",
            "interview",
            "offer",
            "hired",
            "rejected",
            "withdrawn",
        ],
        "StatusEnum": ["active", "expired", "revoked", "invalid"],
        "LessonEnum": ["requirements", "test-cases", "bug-reports", "http-request"],
        "LevelEnum": "contexts.skills.models.SkillClaim.Level",
    },
    "TITLE": "QA Uz API",
    "DESCRIPTION": "QA Uz public API contract.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "OAS_VERSION": "3.1.0",
}

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30
OPS_OUTBOX_DELAY_SECONDS = int(os.getenv("OPS_OUTBOX_DELAY_SECONDS", "60"))
if OPS_OUTBOX_DELAY_SECONDS < 1:
    raise ImproperlyConfigured("OPS_OUTBOX_DELAY_SECONDS must be positive.")
CELERY_IMPORTS = (
    "contexts.platform.tasks",
    "contexts.notifications.tasks",
    "contexts.labs.tasks",
)
CELERY_BEAT_SCHEDULE = {
    "dispatch-pending-outbox": {
        "task": "notifications.dispatch_pending_outbox",
        "schedule": 5.0,
    },
    "observe-background-work": {"task": "platform.observe_background_work", "schedule": 30.0},
    "expire-lab-sessions": {"task": "labs.expire_sessions", "schedule": 10.0},
    "reconcile-lab-cleanup": {"task": "labs.reconcile_cleanup", "schedule": 10.0},
}

AUTH_TOKEN_KEY = os.getenv("AUTH_TOKEN_KEY", "dev-only-auth-token-key-change-me")
AUTH_FIELD_KEY = os.getenv("AUTH_FIELD_KEY", "dev-only-field-key-change-me")
AUTH_BASE_URL = os.getenv("AUTH_BASE_URL", "http://localhost:3000")
AUTH_SESSION_COOKIE = "qa_uz_session"
AUTH_SESSION_TTL_SECONDS = int(os.getenv("AUTH_SESSION_TTL_SECONDS", "43200"))
AUTH_ACTION_TOKEN_TTL_SECONDS = int(os.getenv("AUTH_ACTION_TOKEN_TTL_SECONDS", "3600"))
AUTH_RESET_TOKEN_TTL_SECONDS = int(os.getenv("AUTH_RESET_TOKEN_TTL_SECONDS", "1800"))
AUTH_2FA_CHALLENGE_TTL_SECONDS = int(os.getenv("AUTH_2FA_CHALLENGE_TTL_SECONDS", "300"))
AUTH_INVITATION_TOKEN_TTL_SECONDS = int(os.getenv("AUTH_INVITATION_TOKEN_TTL_SECONDS", "86400"))
AUTH_COOKIE_SECURE = os.getenv("AUTH_COOKIE_SECURE", "false").lower() == "true"
AUTH_LOGIN_ACCOUNT_LIMIT = int(os.getenv("AUTH_LOGIN_ACCOUNT_LIMIT", "5"))
AUTH_LOGIN_IP_LIMIT = int(os.getenv("AUTH_LOGIN_IP_LIMIT", "20"))
AUTH_EMAIL_ACCOUNT_LIMIT = int(os.getenv("AUTH_EMAIL_ACCOUNT_LIMIT", "3"))
AUTH_EMAIL_IP_LIMIT = int(os.getenv("AUTH_EMAIL_IP_LIMIT", "10"))
AUTH_THROTTLE_WINDOW_SECONDS = int(os.getenv("AUTH_THROTTLE_WINDOW_SECONDS", "900"))
BREACHED_PASSWORD_CHECKER = os.getenv("BREACHED_PASSWORD_CHECKER", "demo")

SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_HOST = os.getenv("SMTP_HOST", "mail")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "no-reply@qa-uz.invalid")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "false").lower() == "true"
DEV_EXPOSE_INVITATION_LINKS = os.getenv("DEV_EXPOSE_INVITATION_LINKS", "true").lower() == "true"

LAB_TOKEN_KEY = os.getenv("LAB_TOKEN_KEY", "dev-only-lab-token-key-change-me")
LAB_TRACE_HMAC_KEY = os.getenv("LAB_TRACE_HMAC_KEY", "dev-only-lab-trace-key-change-me")
LAB_INTERNAL_KEY = os.getenv("LAB_INTERNAL_KEY", "dev-only-lab-internal-key-change-me")
LAB_INTERNAL_BASE_URL = os.getenv("LAB_INTERNAL_BASE_URL", "http://shop-lab:8080")
LAB_PUBLIC_LAUNCH_URL = os.getenv("LAB_PUBLIC_LAUNCH_URL", "http://lab.localhost/launch")
LAB_ACTIVE_SESSION_LIMIT = int(os.getenv("LAB_ACTIVE_SESSION_LIMIT", "1"))
LAB_LAUNCH_TOKEN_TTL_SECONDS = int(os.getenv("LAB_LAUNCH_TOKEN_TTL_SECONDS", "300"))
LAB_CLEANUP_DEADLINE_SECONDS = int(os.getenv("LAB_CLEANUP_DEADLINE_SECONDS", "30"))
LAB_CHAOS_CLEANUP_PAUSE_SECONDS = int(os.getenv("LAB_CHAOS_CLEANUP_PAUSE_SECONDS", "0"))
LAB_TRACE_CLOCK_SKEW_SECONDS = int(os.getenv("LAB_TRACE_CLOCK_SKEW_SECONDS", "60"))

CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = AUTH_COOKIE_SECURE
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "observability.logging.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "qa_uz.operations": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}

ORG_DOCUMENT_CLAMD_HOST = os.getenv("ORG_DOCUMENT_CLAMD_HOST", "")
ORG_DOCUMENT_CLAMD_PORT = int(os.getenv("ORG_DOCUMENT_CLAMD_PORT", "3310"))
