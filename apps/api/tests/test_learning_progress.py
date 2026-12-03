import uuid

import pytest
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from contexts.evidence.models import Evidence
from contexts.labs.models import LabTemplate
from contexts.labs.services import create_session
from contexts.platform.models import LessonCompletion
from tests.test_assessments_s4 import Scenario, submit
from tests.test_assessments_s4 import scenario as scenario
from tests.test_labs_s3 import _client, _post

pytestmark = pytest.mark.django_db(transaction=True)


def test_learning_progress_is_private_idempotent_and_separate_from_evidence(
    scenario: Scenario,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = _client(scenario.owner)
    other = _client(scenario.outsider)
    path = "/api/v1/me/learning-progress"
    assert APIClient().get(path).status_code == 401
    assert owner.get(path).json() == {
        "lessons": [],
        "level": 1,
        "labs": 0,
        "achievements": [],
        "points": 0,
        "next_level_at": 40,
    }
    assert _post(owner, path, {"lesson": "unknown"}).status_code == 400

    for lesson in LessonCompletion.Lesson.values:
        result = _post(owner, path, {"lesson": lesson})
        assert result.status_code == 200
        assert _post(owner, path, {"lesson": lesson}).json() == result.json()
    assert result.json()["achievements"] == ["foundations"]
    assert result.json()["level"] == 2
    assert LessonCompletion.objects.count() == len(LessonCompletion.Lesson.values)
    assert other.get(path).json()["lessons"] == []
    export = owner.get("/api/v1/me/data-export").json()
    assert sorted(row["lesson"] for row in export["lesson_completions"]) == sorted(
        LessonCompletion.Lesson.values
    )

    report_id = submit(scenario)
    assert (
        _post(owner, f"/api/v1/submissions/{report_id}/submit", {"version": 1}).status_code == 200
    )
    assert owner.get(path).json()["labs"] == 1
    call_command("seed_shop_lab", verbosity=0)
    template = LabTemplate.objects.get(slug="booking-lab")
    with override_settings(LAB_ACTIVE_SESSION_LIMIT=2):
        session, _ = create_session(
            user_id=scenario.owner.id, template_id=template.pk, idempotency_key=uuid.uuid4()
        )
    defect = session.defects.select_related("defect").get().defect
    scenario.session = session
    scenario.report.update(
        build=f"{session.template_version.build}-{session.seed}",
        area=defect.grading_policy["area"],
        requirement=defect.requirements_ref,
    )
    monkeypatch.setattr("contexts.assessments.services.attempt_limits", lambda _: (2, None))
    submit(scenario)
    progress = owner.get(path).json()
    assert progress["labs"] == 2
    assert progress["level"] == 2
    assert progress["points"] == 40
    assert progress["achievements"] == ["foundations", "first-report", "two-labs"]
    assert not Evidence.objects.filter(subject_id=scenario.owner.id).exists()
    assert owner.get("/api/v1/me/passport").json()["verified"] == []
