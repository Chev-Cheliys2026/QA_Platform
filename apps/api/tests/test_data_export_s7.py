from rest_framework.test import APIClient

from contexts.identity.models import Session
from contexts.profiles.models import CandidateProfile
from tests.test_labs_s3 import _client, _user

URL = "/api/v1/me/data-export"


def test_priv_002_export_is_private_and_scoped_to_session(db: None) -> None:
    owner = _user("export-owner@example.invalid")
    other = _user("export-other@example.invalid")
    CandidateProfile.objects.create(user_id=owner.id, display_name="Private owner")
    CandidateProfile.objects.create(user_id=other.id, display_name="Private other")
    client = _client(owner)
    response = client.get(URL, {"user_id": str(other.id)})
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    assert response["Content-Disposition"] == 'attachment; filename="qa-uz-data-export.json"'
    exported = response.json()
    assert exported["format_version"] == 1
    assert exported["account"][0]["identity__email_normalized"] == "export-owner@example.invalid"
    assert exported["profile"][0]["display_name"] == "Private owner"
    assert exported["applications"] == []
    assert exported["lab_sessions"] == []
    assert exported["notification_preferences"]["contact_requests"]
    for excluded in (str(other.id), "Private other", "token_digest", "password_hash", "oracle_id"):
        assert excluded.encode() not in response.content
    assert APIClient().get(URL).status_code == 401
    Session.objects.filter(user=owner).update(revoked_at=owner.created_at)
    assert client.get(URL).status_code == 401
