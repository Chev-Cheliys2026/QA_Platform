import uuid
from collections.abc import Mapping

from django.db import connection, transaction
from rest_framework.exceptions import NotFound, ValidationError

from contexts.assessments.models import RubricVersion
from contexts.assessments.rubric import WEIGHTS
from contexts.audit.services import record


def rubric_versions() -> list[Mapping[str, object]]:
    return list(RubricVersion.objects.order_by("code").values("code", "weights", "is_published"))


@transaction.atomic
def set_rubric_version(actor: uuid.UUID, target: str, publish: bool, reason: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("LOCK TABLE assessments_rubricversion IN SHARE ROW EXCLUSIVE MODE")
    rubric = RubricVersion.objects.filter(pk=target).first()
    if rubric is None:
        raise NotFound()
    if rubric.is_published == publish:
        return
    if publish:
        weights = rubric.weights
        if (
            not isinstance(weights, dict)
            or set(weights) != set(WEIGHTS)
            or any(type(value) is not int or value <= 0 for value in weights.values())
            or sum(weights.values()) != 100
        ):
            raise ValidationError("The prepared rubric must have valid criteria and sum to 100.")
        previous = RubricVersion.objects.filter(is_published=True).first()
        if previous is not None:
            RubricVersion.objects.filter(pk=previous.pk).update(is_published=False)
            record(actor, "version_replaced", "rubric", previous.pk, reason)
    RubricVersion.objects.filter(pk=target).update(is_published=publish)
    record(actor, "version_published" if publish else "version_revoked", "rubric", target, reason)
