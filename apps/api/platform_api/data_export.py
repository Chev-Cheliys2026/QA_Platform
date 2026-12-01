from django.http import JsonResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request

from contexts.assessments.selectors import export_data as export_assessments
from contexts.consent.selectors import export_data as export_consents
from contexts.evidence.selectors import export_data as export_evidence
from contexts.identity.api.views import AuthenticatedView
from contexts.identity.authentication import authenticated_user
from contexts.identity.selectors import export_data as export_account
from contexts.jobs.selectors import export_data as export_jobs
from contexts.labs.selectors import export_data as export_labs
from contexts.notifications.services import notification_preferences
from contexts.platform.learning import export_learning_progress
from contexts.profiles.selectors import export_data as export_profile
from contexts.skills.selectors import export_data as export_skills


class MyDataExportView(AuthenticatedView):
    @extend_schema(responses={(200, "application/json"): OpenApiTypes.OBJECT})
    def get(self, request: Request) -> JsonResponse:
        owner = authenticated_user(request).id
        data: dict[str, object] = {
            "format_version": 1,
            "generated_at": timezone.now(),
            "notification_preferences": notification_preferences(owner),
        }
        for export in (
            export_account,
            export_profile,
            export_skills,
            export_consents,
            export_labs,
            export_assessments,
            export_evidence,
            export_jobs,
            export_learning_progress,
        ):
            data.update(export(owner))
        return JsonResponse(
            data,
            json_dumps_params={"ensure_ascii": False},
            headers={
                "Content-Disposition": 'attachment; filename="qa-uz-data-export.json"',
                "Cache-Control": "private, no-store",
                "X-Robots-Tag": "noindex, nofollow",
                "Vary": "Cookie",
            },
        )
