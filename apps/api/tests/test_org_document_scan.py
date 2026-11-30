import struct
from unittest.mock import MagicMock

import pytest
from django.test import override_settings

from contexts.orgs.document_scan import ScanStatus, scan_content


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        ([b"stream:", b" OK\0"], ScanStatus.CLEAN),
        ([b"stream: Test-Signature FOUND\0"], ScanStatus.REJECTED),
        ([b"INSTREAM size limit exceeded. ERROR\0"], ScanStatus.PENDING),
        ([b"stream: OK", b""], ScanStatus.PENDING),
    ],
)
@override_settings(ORG_DOCUMENT_CLAMD_HOST="scanner.invalid", ORG_DOCUMENT_CLAMD_PORT=3320)
def test_clamd_instream(monkeypatch: pytest.MonkeyPatch, parts: list[bytes], expected: str) -> None:
    connection = MagicMock()
    client = connection.return_value.__enter__.return_value
    client.recv.side_effect = parts
    monkeypatch.setattr("contexts.orgs.document_scan.socket.create_connection", connection)
    content = b"%PDF-1.7\nexample"
    assert scan_content(content) == expected
    connection.assert_called_once_with(("scanner.invalid", 3320), timeout=3)
    client.sendall.assert_called_once_with(
        b"zINSTREAM\0" + struct.pack("!I", len(content)) + content + b"\0" * 4
    )


@override_settings(ORG_DOCUMENT_CLAMD_HOST="scanner.invalid")
def test_scanner_timeout_leaves_document_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    connect = MagicMock(side_effect=TimeoutError)
    monkeypatch.setattr("contexts.orgs.document_scan.socket.create_connection", connect)
    assert scan_content(b"example") == ScanStatus.PENDING
