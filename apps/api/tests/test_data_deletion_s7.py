from rest_framework.test import APIClient

from contexts.identity.models import AccountEvent, DataDeletionRequest
from tests.test_labs_s3 import _client, _post, _user

URL = "/api/v1/me/data-deletion"


def test_priv_002_deletion_request_is_private_and_idempotent(db: None) -> None:
    owner = _user("deletion-owner@example.invalid")
    other = _user("deletion-other@example.invalid")
    client = _client(owner)
    assert client.get(URL).json() == {"status": "none", "requested_at": None}
    assert APIClient().get(URL).status_code == 401
    assert APIClient().post(URL).status_code == 401
    assert client.post(URL).status_code == 403

    created = _post(client, URL, {"user_id": str(other.id)})
    assert created.status_code == 201
    assert created["Cache-Control"] == "private, no-store"
    assert created.json()["status"] == "pending"
    assert created.json()["requested_at"]

    repeated = _post(client, URL)
    assert repeated.status_code == 200
    assert repeated.json() == created.json() == client.get(URL).json()
    assert _client(other).get(URL).json() == {"status": "none", "requested_at": None}
    assert DataDeletionRequest.objects.get().user_id == owner.id
    assert AccountEvent.objects.filter(user=owner, kind="data_deletion_requested").count() == 1
    exported = client.get("/api/v1/me/data-export")
    assert exported.status_code == 200
    assert exported.json()["deletion_request"]["requested_at"]
