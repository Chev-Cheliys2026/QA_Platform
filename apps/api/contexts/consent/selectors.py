import uuid

from django.db.models import QuerySet

from contexts.consent.models import ConsentReceipt, LegalDocument


def list_active_documents(locale: str) -> QuerySet[LegalDocument]:
    return LegalDocument.objects.filter(locale=locale, is_active=True).order_by("slug")


def list_user_consents(user_id: uuid.UUID) -> QuerySet[ConsentReceipt]:
    return ConsentReceipt.objects.filter(user_id=user_id).select_related("document")
