import uuid
from fractions import Fraction

import pytest
from rest_framework.test import APIClient

from contexts.assessments.models import (
    ReportSimilarity,
    ReproductionCheck,
    RubricVersion,
    Submission,
    SubmissionVersion,
)
from contexts.assessments.rubric import WEIGHTS
from contexts.assessments.similarity import (
    report_shingles,
    save_review_similarity,
    similarity_score,
)
from contexts.labs.services import create_session
from tests.test_assessments_s4 import Scenario, accept_demo_trace, assign, score, submit
from tests.test_assessments_s4 import scenario as scenario
from tests.test_labs_s3 import _client, _post


def test_report_shingles_are_normalized_and_omit_metadata() -> None:
    left = report_shingles(
        {"title": "O‘rin soni noto‘g‘ri.", "steps": ["Open the shopping cart."], "build": "old"}
    )
    right = report_shingles(
        {"title": "OʻRIN SONI NOTOʻGʻRI!", "steps": ["Open the shopping cart"], "build": "new"}
    )
    assert similarity_score(left, right) == 100
    assert similarity_score(set(), set()) == 0
    assert similarity_score({("a", "b", "c")}, {("a", "b", "c"), ("a", "b", "d")}) == Fraction(50)


@pytest.mark.django_db(transaction=True)
def test_similarity_only_in_assigned_reviewer_queue_and_never_blocks(scenario: Scenario) -> None:
    accept_demo_trace(scenario)
    original_id = submit(scenario)
    other_session, _ = create_session(
        user_id=scenario.outsider.id,
        template_id=scenario.session.template_version.template_id,
        idempotency_key=uuid.uuid4(),
    )
    choice = other_session.defects.select_related("defect").get(position=1).defect
    other_report = {
        **scenario.report,
        "build": f"{other_session.template_version.build}-{other_session.seed}",
        "area": choice.grading_policy["area"],
        "requirement": choice.requirements_ref,
    }
    copied = Scenario(
        scenario.outsider,
        scenario.staff,
        scenario.reviewer,
        scenario.second,
        scenario.owner,
        other_session,
        other_report,
    )
    accept_demo_trace(copied)
    copied_id = submit(copied)
    assignment = assign(copied, copied_id, scenario.reviewer)
    assert ReportSimilarity.objects.count() == 1

    path = "/api/v1/review/queue"
    reviewer = _client(scenario.reviewer)
    item = reviewer.get(path).json()[0]
    assert item["similarity"] == {"report_id": original_id, "score": 100}

    owner = _client(scenario.outsider)
    assert owner.get(path).json() == []
    assert _client(scenario.second).get(path).json() == []
    assert APIClient().get(path).status_code == 401
    assert "similarity" not in owner.get(f"/api/v1/submissions/{copied_id}").json()

    score(reviewer, assignment, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{assignment}/finalize", {"confirmed": True}).status_code
        == 204
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("same_defect", "measurement", "reported"),
    [
        (False, Fraction(849, 10), False),
        (False, Fraction(85), True),
        (True, Fraction(919, 10), False),
        (True, Fraction(92), True),
    ],
)
def test_similarity_threshold_adjustment(
    monkeypatch: pytest.MonkeyPatch, same_defect: bool, measurement: Fraction, reported: bool
) -> None:
    monkeypatch.setattr("contexts.assessments.similarity.similarity_score", lambda *_: measurement)
    template = uuid.uuid4()
    rubric = RubricVersion.objects.get(is_published=True)

    def version(owner: uuid.UUID, template_id: uuid.UUID, requirement: str) -> SubmissionVersion:
        report = Submission.objects.create(
            owner_id=owner,
            session_id=uuid.uuid4(),
            template_version_id=template_id,
            build="demo",
            rubric=rubric,
        )
        return SubmissionVersion.objects.create(
            submission=report,
            number=1,
            payload={
                "area": "booking",
                "requirement": requirement,
                "actual": "one two three four five six seven eight nine",
            },
        )

    author = uuid.uuid4()
    target = version(author, template, "first")
    other = version(uuid.uuid4(), template, "first" if same_defect else "second")
    ReproductionCheck.objects.create(version=other, supported=True)

    for excluded in (
        version(author, template, "second"),
        version(uuid.uuid4(), uuid.uuid4(), "second"),
    ):
        ReproductionCheck.objects.create(version=excluded, supported=True)
    version(uuid.uuid4(), template, "second")

    save_review_similarity(target.submission, target)
    signals = list(ReportSimilarity.objects.filter(version=target))
    if reported:
        assert len(signals) == 1
        assert signals[0].matched_version_id == other.pk
        assert signals[0].score == int(measurement)
    else:
        assert signals == []
