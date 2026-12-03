import uuid
from collections.abc import Mapping

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from contexts.audit.services import record
from contexts.labs.models import LabTemplate, LabTemplateVersion
from platform_api.lab_unlock_rules import validate_unlock_rule


def lab_versions() -> list[Mapping[str, object]]:
    return list(
        LabTemplateVersion.objects.order_by("template__slug", "version").values(
            "id", "template__slug", "version", "build", "is_published"
        )
    )


@transaction.atomic
def set_lab_version(actor: uuid.UUID, target: uuid.UUID, publish: bool, reason: str) -> None:
    version = LabTemplateVersion.objects.filter(pk=target).first()
    if version is None:
        raise NotFound()
    LabTemplate.objects.select_for_update().get(pk=version.template_id)
    version.refresh_from_db()
    if version.is_published == publish:
        return
    if publish:
        try:
            validate_unlock_rule(version.unlock_rule)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        if not 0 < version.defect_selection_count <= version.defects.count():
            raise ValidationError("The lab has insufficient prepared cases.")
        previous = version.template.versions.filter(is_published=True).first()
        if previous is not None:
            version.template.versions.filter(pk=previous.pk).update(is_published=False)
            record(actor, "version_replaced", "lab", previous.pk, reason)
    changes: dict[str, object] = {"is_published": publish}
    if publish and version.published_at is None:
        changes["published_at"] = timezone.now()
    LabTemplateVersion.objects.filter(pk=target).update(**changes)
    record(actor, "version_published" if publish else "version_revoked", "lab", target, reason)
