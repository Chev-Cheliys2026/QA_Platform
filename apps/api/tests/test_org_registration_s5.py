import uuid
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from contexts.identity.models import StaffAssignment
from contexts.orgs.models import Organization, OrganizationDocument
from tests.test_labs_s3 import _client, _post, _user
from tests.test_profiles_s2 import _profile, _put

pytestmark = pytest.mark.django_db(transaction=True)


def test_company_registration_documents_and_publication_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    status = OrganizationDocument.ScanStatus
    verdict = status.PENDING
    monkeypatch.setattr("contexts.orgs.document_scan.scan_content", lambda _: verdict)
    actor, foreign_actor, staff = map(
        _user,
        ("reg-owner@example.invalid", "reg-foreign@example.invalid", "reg-staff@example.invalid"),
    )
    StaffAssignment.objects.create(user=staff)
    owner, foreign, moderator = map(_client, (actor, foreign_actor, staff))
    route = "/api/v1/me/organizations"
    payload: dict[str, object] = {
        "name": "Demo company",
        "brand": "Demo",
        "website": "https://example.invalid",
        "city": "Tashkent",
        "industry": "Software",
        "size": "11-50",
    }

    def org(client: APIClient) -> str:
        key = uuid.uuid4()
        response = _post(client, route, payload, idempotency_key=key)
        assert response.status_code == 201
        assert (
            _post(client, route, payload, idempotency_key=key).json()["id"] == response.json()["id"]
        )
        return str(response.json()["id"])

    organization = org(owner)
    unrelated = org(foreign)
    assert unrelated != organization
    assert Organization.objects.count() == 2
    assert owner.get(route).json()[0]["registration"] == "draft"
    submit = f"{route}/{organization}/submit"
    decision = f"/api/v1/admin/orgs/{organization}/verification"
    payload_verified = {"verified": True, "reason": "documents_checked"}
    assert _post(owner, submit).status_code == 400
    assert _put(moderator, decision, payload_verified).status_code == 409
    files = f"/api/v1/orgs/{organization}/documents"

    def upload(blob: bytes) -> Any:
        return owner.post(
            files,
            {"file": SimpleUploadedFile("demo.pdf", blob)},
            format="multipart",
            HTTP_X_CSRFTOKEN=owner.cookies["csrftoken"].value,
        )

    assert upload(b"invalid document").status_code == 400
    contents = b"%PDF-1.7\ntest document"
    response = upload(contents)
    assert response.status_code == 201
    document_id = response.json()["id"]
    document = f"{files}/{document_id}"
    assert response.json()["scan_status"] == "pending"
    assert owner.get(document).status_code == 404
    assert moderator.get(document).status_code == 404
    assert _post(owner, submit).status_code == 400
    verdict = status.REJECTED
    rejected_file = upload(b"%PDF-1.7\nblocked document").json()
    assert rejected_file["scan_status"] == "rejected"
    rejected_url = f"{files}/{rejected_file['id']}"
    assert owner.get(rejected_url).status_code == 404
    verdict = status.CLEAN
    assert upload(contents).json()["id"] == document_id
    assert _post(owner, submit).status_code == 400
    assert (
        owner.delete(rejected_url, HTTP_X_CSRFTOKEN=owner.cookies["csrftoken"].value).status_code
        == 204
    )
    assert OrganizationDocument.objects.count() == 1
    assert foreign.get(document).status_code == 404
    assert moderator.get(document).status_code == 404
    assert moderator.get(decision).json()["documents"] == []
    downloaded = owner.get(document)
    assert downloaded.status_code == 200 and downloaded.content == contents
    assert downloaded["Content-Disposition"].startswith("attachment")
    assert downloaded["Cache-Control"] == "private, no-store"
    assert downloaded["X-Content-Type-Options"] == "nosniff"
    assert _post(foreign, submit).status_code == 404
    assert _post(owner, submit).status_code == 204
    OrganizationDocument.objects.filter(pk=document_id).update(scan_status=status.PENDING)
    assert moderator.get(document).status_code == 404
    assert moderator.get(decision).json()["documents"] == []
    assert _put(moderator, decision, payload_verified).status_code == 409
    with override_settings(ORG_DOCUMENT_CLAMD_HOST="scanner.invalid"):
        call_command("scan_org_documents")
    assert moderator.get(document).status_code == 200
    assert moderator.get(decision).json()["documents"][0]["id"] == document_id
    assert foreign.get(document).status_code == 404
    assert foreign.get(f"/api/v1/orgs/{unrelated}/documents/{document_id}").status_code == 404
    assert upload(contents).status_code == 409
    assert _put(owner, decision, payload_verified).status_code == 403
    assert (
        _put(moderator, decision, {"verified": False, "reason": "replace_document"}).status_code
        == 204
    )
    rejected = owner.get(route).json()[0]
    assert rejected["registration"] == "rejected"
    assert rejected["last_decision_reason"] == "replace_document"
    assert (
        _put(owner, f"{route}/{organization}", {**payload, "city": "Samarkand"}).status_code == 204
    )
    assert _post(owner, submit).status_code == 204
    candidate, _, visibility = _profile(_user("reg-candidate@example.invalid"))
    assert _put(candidate, "/api/v1/me/visibility", {"mode": "employers"}).status_code == 200
    profile = f"/api/v1/candidates/{visibility.public_id}"
    assert owner.get(profile).status_code == 404
    response = _post(
        owner,
        f"/api/v1/orgs/{organization}/jobs",
        {
            "title": "Demo role",
            "level": "intern",
            "work_format": "remote",
            "employment": "internship",
        },
    )
    assert response.status_code == 201
    job = f"/api/v1/jobs/{response.json()['id']}"
    assert _post(owner, f"{job}/actions", {"action": "submit", "revision": 1}).status_code == 403
    assert _put(moderator, decision, payload_verified).status_code == 204
    assert owner.get(route).json()[0]["registration"] == "approved"
    assert owner.get(profile).status_code == 200
    assert foreign.get(profile).status_code == 404
    assert _post(owner, f"{job}/actions", {"action": "submit", "revision": 1}).status_code == 200
    assert (
        _post(
            moderator, f"{job}/actions", {"action": "publish", "revision": 2, "reason": "approved"}
        ).status_code
        == 200
    )
    assert APIClient().get(job).status_code == 200
