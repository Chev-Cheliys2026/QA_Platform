import uuid
from collections.abc import Iterable

from django.db import transaction

from contexts.consent.models import ConsentReceipt, ConsentWithdrawal, LegalDocument


def validate_consent_documents(
    *, document_ids: Iterable[uuid.UUID], locale: str
) -> list[LegalDocument]:
    requested = list(document_ids)
    documents = list(LegalDocument.objects.filter(id__in=requested, is_active=True, locale=locale))
    if len(documents) != len(requested):
        raise ValueError("Unknown or inactive legal document")
    return documents


@transaction.atomic
def record_consents(
    *, user_id: uuid.UUID, document_ids: Iterable[uuid.UUID], locale: str
) -> list[ConsentReceipt]:
    documents = validate_consent_documents(document_ids=document_ids, locale=locale)
    return [
        ConsentReceipt.objects.create(
            user_id=user_id,
            document=document,
            purpose=document.purpose,
            locale=locale,
        )
        for document in documents
    ]


@transaction.atomic
def withdraw_consent(*, user_id: uuid.UUID, receipt_id: uuid.UUID) -> ConsentWithdrawal:
    receipt = ConsentReceipt.objects.get(id=receipt_id, user_id=user_id)
    if ConsentWithdrawal.objects.filter(receipt=receipt).exists():
        raise ValueError("Consent already withdrawn")
    return ConsentWithdrawal.objects.create(user_id=user_id, receipt=receipt)
