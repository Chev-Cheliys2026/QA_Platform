import logging
import socket
import struct
import uuid

from django.conf import settings
from django.http import Http404

from contexts.orgs.models import OrganizationDocument

logger = logging.getLogger(__name__)
ScanStatus = OrganizationDocument.ScanStatus


def scan_content(content: bytes) -> str:
    host = settings.ORG_DOCUMENT_CLAMD_HOST
    if not host:
        return ScanStatus.PENDING
    try:
        with socket.create_connection((host, settings.ORG_DOCUMENT_CLAMD_PORT), timeout=3) as clamd:
            clamd.sendall(b"zINSTREAM\0" + struct.pack("!I", len(content)) + content + b"\0" * 4)
            response = bytearray()
            while len(response) < 4096 and not response.endswith(b"\0"):
                chunk = clamd.recv(4096 - len(response))
                if not chunk:
                    break
                response.extend(chunk)
    except OSError:
        logger.warning("organization_document_scanner_unavailable")
        return ScanStatus.PENDING
    if response == b"stream: OK\0":
        return ScanStatus.CLEAN
    if response.startswith(b"stream: ") and response.endswith(b" FOUND\0"):
        return ScanStatus.REJECTED
    logger.warning("organization_document_scanner_invalid_response")
    return ScanStatus.PENDING


def scan_document(document_id: uuid.UUID) -> OrganizationDocument:
    documents = OrganizationDocument.objects.filter(pk=document_id)
    document = documents.first()
    if document is None:
        raise Http404
    if document.scan_status == ScanStatus.PENDING:
        verdict = scan_content(bytes(document.content))
        if verdict != ScanStatus.PENDING:
            documents.filter(scan_status=ScanStatus.PENDING).update(scan_status=verdict)
        document = documents.defer("content").first()
        if document is None:
            raise Http404
    return document
