"""Opt-in local API latency probe, run explicitly with pytest -s."""

import math
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import pytest
from django.core.management import call_command
from django.db import connections
from django.utils import timezone

from contexts.assessments.models import RubricVersion, Submission, SubmissionVersion
from contexts.jobs.models import Application, ApplicationEvent, Job
from contexts.labs.models import LabTemplate
from contexts.skills.models import Skill, SkillClaim
from tests.test_labs_s3 import _client, _post, _user

WORKERS = 5


def measure(label: str, count: int, request: Callable[[int], None]) -> None:
    def timed(index: int) -> float:
        started = time.perf_counter()
        try:
            request(index)
            return (time.perf_counter() - started) * 1000
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        samples = sorted(pool.map(timed, range(count)))
    print(f"{label}: n={count}, p95={samples[math.ceil(count * 0.95) - 1]:.1f} ms")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("sample", [1, 2])
def test_local_api_baseline(sample: int) -> None:
    call_command("seed_shop_lab", verbosity=0)
    call_command("loaddata", "fixtures/demo/taxonomy_s2.json", verbosity=0)
    template = LabTemplate.objects.get(slug="shop-lab")
    users = [_user(f"perf-{index}@example.invalid") for index in range(20)]
    rubric, _ = RubricVersion.objects.get_or_create(code="perf", defaults={"weights": {}})
    reports = Submission.objects.bulk_create(
        [
            Submission(
                owner_id=user.id,
                session_id=uuid.uuid4(),
                template_version_id=template.id,
                build="demo",
                rubric=rubric,
            )
            for user in users[:WORKERS]
            for _ in range(200)
        ]
    )
    SubmissionVersion.objects.bulk_create(
        [
            SubmissionVersion(
                submission=report,
                number=version,
                payload={"title": "Demo report", "actual": "Demo detail " * 60},
            )
            for report in reports
            for version in range(1, 4)
        ]
    )
    skills = list(Skill.objects.order_by("pk")[:10])
    SkillClaim.objects.bulk_create(
        [
            SkillClaim(
                user_id=user.id,
                skill=skill,
                source=SkillClaim.Source.SELF,
                level=SkillClaim.Level.BEGINNER,
            )
            for user in users[:WORKERS]
            for skill in skills
        ]
    )
    jobs = Job.objects.bulk_create(
        [Job(organization_id=uuid.uuid4(), content={"title": "Demo vacancy"}) for _ in range(10)]
    )
    applications = Application.objects.bulk_create(
        [
            Application(
                job=job,
                candidate_id=user.id,
                job_revision=1,
                job_title="Demo vacancy",
                sharing_consent_at=timezone.now(),
                profile_snapshot={},
                evidence_snapshot=[],
                request_key=uuid.uuid4(),
                request_hash="synthetic",
            )
            for user in users[:WORKERS]
            for job in jobs
        ]
    )
    ApplicationEvent.objects.bulk_create(
        [
            ApplicationEvent(
                application=application,
                version=1,
                status=application.status,
                actor_user_id=application.candidate_id,
            )
            for application in applications
        ]
    )
    clients = [_client(user) for user in users]
    readers = [_client(users[index % WORKERS]) for index in range(60)]
    print(f"sample={sample}, workers={WORKERS}")

    def read(index: int, path: str) -> None:
        response = readers[index].get(path)
        assert response.status_code == 200
        if path.endswith("data-export"):
            assert len(response.json()["submission_versions"]) == 600

    for label, path in (
        ("passport", "/api/v1/me/passport"),
        ("applications", "/api/v1/me/applications"),
        ("export", "/api/v1/me/data-export"),
    ):
        measure(label, 60, partial(read, path=path))

    keys = [uuid.uuid4() for _ in users]
    path = f"/api/v1/labs/{template.id}/sessions"

    session_ids: dict[int, str] = {}

    def start(index: int) -> None:
        response = _post(clients[index], path, idempotency_key=keys[index])
        assert response.status_code == 201
        session_ids[index] = response.json()["id"]

    measure("lab session create", 20, start)
    retry = _post(clients[0], path, idempotency_key=keys[0])
    assert retry.status_code == 201
    assert retry.json()["id"] == session_ids[0]
    denied = _post(clients[0], path, idempotency_key=uuid.uuid4())
    assert denied.status_code == 403
    assert denied.json()["code"] == "quota_exceeded"

    concurrent_owner = _user("perf-quota@example.invalid")
    concurrent_clients = [_client(concurrent_owner), _client(concurrent_owner)]
    concurrent_keys = [uuid.uuid4(), uuid.uuid4()]

    def race(index: int) -> tuple[int, str]:
        try:
            response = _post(
                concurrent_clients[index], path, idempotency_key=concurrent_keys[index]
            )
            return response.status_code, str(response.json().get("code", ""))
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(race, range(2))) == [(201, ""), (403, "quota_exceeded")]
