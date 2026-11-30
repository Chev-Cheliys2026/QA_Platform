from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.http import Http404

from contexts.orgs.document_scan import ScanStatus, scan_document
from contexts.orgs.models import OrganizationDocument


class Command(BaseCommand):
    help = "Scan quarantined organization documents, including pre-existing uploads."

    def handle(self, *args: object, **options: object) -> None:
        if not settings.ORG_DOCUMENT_CLAMD_HOST:
            raise CommandError("Configure ORG_DOCUMENT_CLAMD_HOST before scanning documents.")
        pending = OrganizationDocument.objects.filter(scan_status=ScanStatus.PENDING)
        for document_id in pending.values_list("pk", flat=True).iterator():
            try:
                scan_document(document_id)
            except Http404:
                continue
        if pending.exists():
            raise CommandError("Some documents remain in quarantine.")
