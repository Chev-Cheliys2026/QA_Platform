import uuid

from django.db.models import QuerySet

from contexts.consent.models import ConsentReceipt, LegalDocument


def list_active_documents(locale: str) -> QuerySet[LegalDocument]:
    return LegalDocument.objects.filter(locale=locale, is_active=True).order_by("slug")


def list_user_consents(user_id: uuid.UUID) -> QuerySet[ConsentReceipt]:
    return ConsentReceipt.objects.filter(user_id=user_id).select_related("document")


def export_data(user_id: uuid.UUID) -> dict[str, object]:
    from contexts.consent.models import ConsentReceipt, ConsentWithdrawal

    return {
        "consents": list(
            ConsentReceipt.objects.filter(user_id=user_id)
            .order_by("pk")
            .values("id", "document__slug", "document__version", "locale", "purpose", "accepted_at")
        ),
        "consent_withdrawals": list(
            ConsentWithdrawal.objects.filter(user_id=user_id)
            .order_by("pk")
            .values("receipt_id", "withdrawn_at")
        ),
    }
