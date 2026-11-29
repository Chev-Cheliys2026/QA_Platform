import json
import logging
from datetime import timedelta
from typing import Any, Protocol, cast

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from contexts.identity.models import Identity, StaffAssignment, User
from contexts.identity.services import create_session
from contexts.orgs.models import Organization, OrgMembership, OrgVerificationDecision
from contexts.profiles.models import (
    CandidateProfile,
    ProfileVisibility,
    VisibilityGrant,
    VisibilityGrantRevocation,
)
from contexts.skills.models import Skill, SkillClaim, SkillPrerequisite, TaxonomyVersion
from observability.logging import JsonFormatter

pytestmark = pytest.mark.django_db(transaction=True)


class _Response(Protocol):
    status_code: int

    def json(self) -> Any: ...

    def __getitem__(self, key: str) -> str: ...


@pytest.fixture
def taxonomy() -> None:
    call_command("loaddata", "fixtures/demo/taxonomy_s2.json", verbosity=0)


def _user(email: str, locale: str = "uz-Latn-UZ") -> User:
    user = User.objects.create(locale=locale)
    Identity.objects.create(user=user, email_normalized=email, verified_at=timezone.now())
    return user


def _client(user: User) -> APIClient:
    client = APIClient(enforce_csrf_checks=True)
    _, raw = create_session(user)
    client.cookies["qa_uz_session"] = raw
    assert client.get("/api/v1/auth/csrf").status_code == 200
    return client


def _post(client: APIClient, path: str, data: dict[str, object]) -> _Response:
    return cast(
        _Response,
        client.post(
            path,
            data,
            format="json",
            HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
        ),
    )


def _put(client: APIClient, path: str, data: dict[str, object]) -> _Response:
    return cast(
        _Response,
        client.put(
            path,
            data,
            format="json",
            HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
        ),
    )


def _patch(client: APIClient, path: str, data: dict[str, object]) -> _Response:
    return cast(
        _Response,
        client.patch(
            path,
            data,
            format="json",
            HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
        ),
    )


def _delete(client: APIClient, path: str) -> _Response:
    return cast(
        _Response,
        client.delete(path, HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value),
    )


def _profile(user: User) -> tuple[APIClient, CandidateProfile, ProfileVisibility]:
    client = _client(user)
    response = client.get("/api/v1/me/profile")
    assert response.status_code == 200
    profile = CandidateProfile.objects.get(user_id=user.id)
    return client, profile, profile.visibility


def _assert_private_headers(response: _Response) -> None:
    assert response["Cache-Control"] == "private, no-store"
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert "Cookie" in response["Vary"]


def test_tc_prof_001_profile_defaults_private_and_sanitizes_input() -> None:
    """TC-PROF-001 [PROF-001, PROF-002, PRIV-003]."""
    user = _user("owner@example.invalid")
    client, profile, visibility = _profile(user)
    assert visibility.mode == ProfileVisibility.Mode.PRIVATE
    assert profile.open_to_offers is False

    response = _patch(
        client,
        "/api/v1/me/profile",
        {
            "locale": "ru-UZ",
            "display_name": "  Demo\u200b   Candidate  ",
            "city": "  Toshkent  ",
            "goal": "first_job",
            "experience_years": 2,
            "work_formats": ["remote", "hybrid"],
            "hours_per_week": 20,
            "open_to_offers": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["display_name"] == "Demo Candidate"
    assert response.json()["locale"] == "ru-UZ"
    assert response.json()["open_to_offers"] is True
    _assert_private_headers(response)


def test_tc_prof_002_profile_rejects_invalid_boundaries() -> None:
    """TC-PROF-002 [PROF-001]: profile limits and enum validation are server-side."""
    client, _, _ = _profile(_user("owner@example.invalid"))
    assert _patch(client, "/api/v1/me/profile", {"experience_years": 61}).status_code == 422
    assert _patch(client, "/api/v1/me/profile", {"hours_per_week": 0}).status_code == 422
    assert (
        _patch(client, "/api/v1/me/profile", {"work_formats": ["remote", "remote"]}).status_code
        == 422
    )


def test_tc_priv_003_private_profile_is_concealed_from_everyone_else() -> None:
    """TC-PRIV-003 [PRIV-003]: private profile returns the same 404 for all outsiders."""
    _, _, visibility = _profile(_user("owner@example.invalid"))
    path = f"/api/v1/candidates/{visibility.public_id}"
    anonymous = cast(_Response, APIClient().get(path))
    foreign = cast(_Response, _client(_user("foreign@example.invalid")).get(path))
    assert anonymous.status_code == foreign.status_code == 404
    assert anonymous.json()["code"] == foreign.json()["code"] == "not_found"
    _assert_private_headers(anonymous)


def test_tc_priv_004_link_visibility_rotates_and_revokes_old_link() -> None:
    """TC-PRIV-004 [PRIV-003]: link mode is unlisted and old links stop immediately."""
    client, _, visibility = _profile(_user("owner@example.invalid"))
    first = _put(client, "/api/v1/me/visibility", {"mode": "link"}).json()["public_id"]
    assert APIClient().get(f"/api/v1/candidates/{first}").status_code == 200
    assert _put(client, "/api/v1/me/visibility", {"mode": "private"}).status_code == 200
    assert APIClient().get(f"/api/v1/candidates/{first}").status_code == 404
    second = _put(client, "/api/v1/me/visibility", {"mode": "link"}).json()["public_id"]
    assert first != second != str(visibility.public_id)
    assert APIClient().get(f"/api/v1/candidates/{first}").status_code == 404
    assert APIClient().get(f"/api/v1/candidates/{second}").status_code == 200


@pytest.mark.usefixtures("taxonomy")
def test_tc_priv_005_employers_mode_requires_verified_organization() -> None:
    """TC-PRIV-005 [ORG-002, PRIV-003, PRIV-004]: verification controls employer access."""
    owner_client, _, visibility = _profile(_user("owner@example.invalid"))
    _put(owner_client, "/api/v1/me/visibility", {"mode": "employers"})
    employer = _user("employer@example.invalid")
    foreign = _user("foreign@example.invalid")
    staff = _user("staff@example.invalid")
    StaffAssignment.objects.create(user=staff)
    staff_client = _client(staff)
    organization = Organization.objects.create(name="Demo employer", is_demo=True)
    foreign_org = Organization.objects.create(name="Demo unrelated employer", is_demo=True)
    membership = OrgMembership.objects.create(
        organization=organization, user_id=employer.id, role=OrgMembership.Role.OWNER
    )
    OrgMembership.objects.create(
        organization=foreign_org, user_id=foreign.id, role=OrgMembership.Role.MEMBER
    )
    path = f"/api/v1/candidates/{visibility.public_id}"
    decision = f"/api/v1/admin/orgs/{organization.id}/verification"
    employer_client = _client(employer)
    assert employer_client.get(path).status_code == 404
    assert employer_client.get(f"{path}/passport").status_code == 404
    data = {"verified": True, "reason": "documents_checked"}
    assert _put(employer_client, decision, data).status_code == 403
    assert not OrgVerificationDecision.objects.exists()
    assert employer_client.get("/api/v1/admin/orgs").status_code == 403
    assert employer_client.get(decision).status_code == 403
    assert staff_client.get("/api/v1/admin/orgs?limit=1").json()["count"] == 2
    assert len(staff_client.get("/api/v1/admin/orgs?limit=1").json()["results"]) == 1
    assert staff_client.get(decision).json()["decisions"] == []
    assert _put(staff_client, decision, data).status_code == 204
    assert _put(staff_client, decision, data).status_code == 204
    assert OrgVerificationDecision.objects.get().actor_user_id == staff.id
    employer_response = cast(_Response, employer_client.get(path))
    assert employer_response.status_code == 200
    assert employer_client.get(f"{path}/passport").status_code == 200
    assert "contact_email" not in employer_response.json()
    assert _client(foreign).get(path).status_code == 404
    assert APIClient().get(path).status_code == 404
    membership.active = False
    membership.save(update_fields=["active"])
    assert employer_client.get(path).status_code == 404
    membership.active = True
    membership.save(update_fields=["active"])
    assert _put(staff_client, decision, {"verified": False, "reason": "revoked"}).status_code == 204
    assert employer_client.get(path).status_code == 404
    assert employer_client.get(f"{path}/passport").status_code == 404
    assert owner_client.get(path).status_code == 200
    assert OrgVerificationDecision.objects.count() == 2
    history = staff_client.get(decision).json()
    assert not history["is_verified"]
    assert [entry["reason"] for entry in history["decisions"]] == ["revoked", "documents_checked"]


def test_tc_priv_006_grant_controls_contacts_and_revocation_is_immediate() -> None:
    """TC-PRIV-006 [PRIV-004]: address grant controls contacts and is append-only."""
    owner_client, profile, visibility = _profile(_user("owner@example.invalid"))
    employer = _user("employer@example.invalid")
    organization = Organization.objects.create(name="Demo employer", is_demo=True)
    OrgMembership.objects.create(
        organization=organization, user_id=employer.id, role=OrgMembership.Role.MEMBER
    )
    created = _post(
        owner_client,
        "/api/v1/me/visibility-grants",
        {
            "organization_id": str(organization.id),
            "purpose": "demo hiring review",
            "contact_access": True,
            "expires_at": (timezone.now() + timedelta(days=2)).isoformat(),
        },
    )
    assert created.status_code == 201
    grant = VisibilityGrant.objects.get(profile=profile)
    path = f"/api/v1/candidates/{visibility.public_id}"
    visible = cast(_Response, _client(employer).get(path))
    assert visible.status_code == 200
    assert visible.json()["contact_email"] == "owner@example.invalid"
    employer_client = _client(employer)
    assert (
        _post(
            employer_client,
            f"/api/v1/me/visibility-grants/{grant.id}/revoke",
            {"reason": "foreign attempt"},
        ).status_code
        == 404
    )
    assert (
        _post(
            owner_client,
            f"/api/v1/me/visibility-grants/{grant.id}/revoke",
            {"reason": "demo completed"},
        ).status_code
        == 200
    )
    denied = cast(_Response, _client(employer).get(path))
    assert denied.status_code == 404
    _assert_private_headers(denied)
    assert VisibilityGrantRevocation.objects.filter(grant=grant).exists()
    with pytest.raises(ValueError):
        grant.delete()


def test_tc_priv_007_expired_or_foreign_grant_never_opens_profile() -> None:
    """TC-PRIV-007 [PRIV-004]: TTL and recipient organization are enforced."""
    owner = _user("owner@example.invalid")
    _, profile, visibility = _profile(owner)
    recipient = Organization.objects.create(name="Recipient", is_demo=True)
    foreign = Organization.objects.create(name="Foreign", is_demo=True)
    recipient_user = _user("recipient@example.invalid")
    foreign_user = _user("foreign@example.invalid")
    OrgMembership.objects.create(
        organization=recipient, user_id=recipient_user.id, role=OrgMembership.Role.MEMBER
    )
    OrgMembership.objects.create(
        organization=foreign, user_id=foreign_user.id, role=OrgMembership.Role.MEMBER
    )
    VisibilityGrant.objects.create(
        profile=profile,
        organization_id=recipient.id,
        purpose="expired demo",
        contact_access=True,
        expires_at=timezone.now() - timedelta(seconds=1),
        created_by_user_id=owner.id,
    )
    path = f"/api/v1/candidates/{visibility.public_id}"
    assert _client(recipient_user).get(path).status_code == 404
    assert _client(foreign_user).get(path).status_code == 404


def test_tc_skl_001_taxonomy_is_versioned_localized_and_has_prerequisites(
    taxonomy: None,
) -> None:
    """TC-SKL-001 [SKL-001, I18N-001]: seven skills have aliases in all locales."""
    del taxonomy
    assert TaxonomyVersion.objects.get(is_active=True).version == "demo-1.0.0"
    assert Skill.objects.count() == 7
    assert SkillPrerequisite.objects.count() == 3
    for locale in ("uz-Latn-UZ", "ru-UZ", "en"):
        response = APIClient().get(f"/api/v1/skills?locale={locale}")
        assert response.status_code == 200
        assert len(response.json()["skills"]) == 7
    test_design = next(
        item
        for item in APIClient().get("/api/v1/skills?locale=en").json()["skills"]
        if item["slug"] == "test-design"
    )
    assert test_design["aliases"] == ["Test design"]
    assert len(test_design["prerequisite_ids"]) == 1


def test_tc_skl_002_claim_replacement_and_foreign_revoke_are_safe(taxonomy: None) -> None:
    """TC-SKL-002 [SKL-002, AUTH-006]: claims are owned, versioned by replacement."""
    del taxonomy
    owner = _user("owner@example.invalid")
    owner_client = _client(owner)
    skill = Skill.objects.get(slug="bug-reporting")
    first = _post(
        owner_client,
        "/api/v1/me/claims",
        {"skill_id": str(skill.id), "level": "beginner", "source": "self"},
    )
    second = _post(
        owner_client,
        "/api/v1/me/claims",
        {"skill_id": str(skill.id), "level": "advanced", "source": "work"},
    )
    assert first.status_code == second.status_code == 201
    assert SkillClaim.objects.filter(user_id=owner.id).count() == 2
    assert SkillClaim.objects.filter(user_id=owner.id, revoked_at__isnull=True).count() == 1
    active_id = second.json()["id"]
    foreign_client = _client(_user("foreign@example.invalid"))
    assert _delete(foreign_client, f"/api/v1/me/claims/{active_id}").status_code == 404
    assert _delete(owner_client, f"/api/v1/me/claims/{active_id}").status_code == 204


def test_tc_skl_003_passport_keeps_categories_separate(taxonomy: None) -> None:
    """TC-SKL-003 [SKL-003, EVD-004]: no unified QA score exists."""
    del taxonomy
    user = _user("owner@example.invalid")
    client = _client(user)
    skill = Skill.objects.get(slug="test-design")
    assert (
        _post(
            client,
            "/api/v1/me/claims",
            {"skill_id": str(skill.id), "level": "intermediate", "source": "education"},
        ).status_code
        == 201
    )
    response = cast(_Response, client.get("/api/v1/me/passport"))
    payload = response.json()
    assert response.status_code == 200
    assert set(payload) == {"claimed", "course", "verified", "evidence"}
    assert len(payload["claimed"]) == 1
    assert payload["course"] == payload["verified"] == payload["evidence"] == []
    serialized = str(payload).casefold()
    assert "percent" not in serialized and "score" not in serialized and "rating" not in serialized
    _assert_private_headers(response)


def test_tc_priv_008_public_profile_is_noindex_and_never_exposes_contacts() -> None:
    """TC-PRIV-008 [PRIV-003, PRIV-004]: public is direct-link, noindex and contact-free."""
    owner_client, _, visibility = _profile(_user("owner@example.invalid"))
    _put(owner_client, "/api/v1/me/visibility", {"mode": "public"})
    response = cast(_Response, APIClient().get(f"/api/v1/candidates/{visibility.public_id}"))
    assert response.status_code == 200
    assert "contact_email" not in response.json()
    _assert_private_headers(response)
    assert APIClient().get("/api/v1/candidates?query=owner").status_code == 404


def test_tc_priv_009_anonymous_cannot_use_owner_endpoints() -> None:
    """TC-PRIV-009 [AUTH-006, PRIV-003]: owner endpoints reject anonymous callers."""
    client = APIClient(enforce_csrf_checks=True)
    assert client.get("/api/v1/me/profile").status_code in (401, 403)
    assert client.get("/api/v1/me/visibility").status_code in (401, 403)
    assert client.get("/api/v1/me/claims").status_code in (401, 403)
    assert client.get("/api/v1/me/passport").status_code in (401, 403)


def test_tc_priv_010_public_profile_identifier_is_not_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """TC-PRIV-010 [PRIV-003]: dynamic profile identifiers are replaced by route patterns."""
    public_id = "01a1e2fd-aa24-7112-a876-97b8941150cc"
    with caplog.at_level(logging.INFO, logger="qa_uz.request"):
        assert APIClient().get(f"/api/v1/candidates/{public_id}").status_code == 404
    application_records = [record for record in caplog.records if record.name == "qa_uz.request"]
    assert public_id not in " ".join(record.getMessage() for record in application_records)
    assert any(
        getattr(record, "path", None) == "api/v1/candidates/<uuid:public_id>"
        for record in application_records
    )
    django_record = next(record for record in caplog.records if record.name == "django.request")
    rendered = json.loads(JsonFormatter().format(django_record))
    assert public_id not in str(rendered)
    assert rendered["path"] == "api/v1/candidates/<uuid:public_id>"
