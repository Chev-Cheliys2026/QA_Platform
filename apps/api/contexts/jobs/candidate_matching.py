import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.paginator import EmptyPage, Paginator
from django.utils import timezone
from rest_framework.exceptions import NotFound

from contexts.audit.services import record_candidate_matching
from contexts.evidence.selectors import (
    RecruitingEvidence,
    high_volume_employers,
    recruiting_evidence,
)
from contexts.jobs.access import candidate_matching_jobs
from contexts.jobs.employer_tasks import company_tasks
from contexts.jobs.models import EmployerOffer
from contexts.labs.selectors import published_training_slugs
from contexts.matching.services import coverage
from contexts.profiles.selectors import employer_discoverable_profiles
from platform_api.skill_levels import level_rank


@dataclass
class CandidateMatch:
    public_id: uuid.UUID
    display_name: str
    confirmed: list[str]
    missing: list[str]
    evidence: list[RecruitingEvidence]


def platform_covered_skills(evidence: list[RecruitingEvidence]) -> set[str]:
    return {item["skill_slug"] for item in evidence if item["issuer_type"] == "platform"}


def assignment_path(
    evidence: RecruitingEvidence,
    lab_slugs: dict[uuid.UUID, str],
    employer_assignments: dict[uuid.UUID, uuid.UUID],
) -> str | None:
    version = evidence["template_version_id"]
    if evidence["issuer_type"] == "platform" and version is not None:
        slug = lab_slugs.get(version)
        return f"/lab#lab-{slug}" if slug else None
    offer = evidence["employer_offer_id"]
    if offer is not None and offer in employer_assignments:
        return f"/jobs/tasks/assignment/{employer_assignments[offer]}"
    return f"/verify/{evidence['id']}#employer-task" if evidence["employer_task_title"] else None


def candidate_matches(
    actor: uuid.UUID,
    job_id: uuid.UUID,
    *,
    page_number: int,
    page_size: int,
    minimum_level: str | None,
    platform_only: bool,
) -> dict[str, Any]:
    job = candidate_matching_jobs(actor).filter(pk=job_id).first()
    if job is None:
        raise NotFound()
    required = job.content["required_skills"]
    vacancy_levels = job.content.get("required_skill_levels", {})
    now = timezone.now()
    profiles = employer_discoverable_profiles().exclude(user_id=actor)
    subjects = profiles.order_by().values_list("user_id", flat=True)
    by_subject: dict[uuid.UUID, list[RecruitingEvidence]] = defaultdict(list)
    for item in recruiting_evidence(subjects, required, now=now):
        if not platform_only or item["issuer_type"] == "platform":
            by_subject[item["subject_id"]].append(item)

    matches = []
    levels = {
        skill: max(
            (level for level in (vacancy_levels.get(skill), minimum_level) if level is not None),
            key=level_rank,
            default="",
        )
        for skill in required
    }
    for user_id, public_id, display_name in profiles.values_list(
        "user_id", "visibility__public_id", "display_name"
    ).iterator(chunk_size=500):
        items = by_subject.get(user_id, [])
        lookup = {str(item["id"]): item for item in items}
        explained = coverage(
            required,
            [
                {
                    "id": key,
                    "skill_slug": item["skill_slug"],
                    "confirmed_level": item["confirmed_level"],
                }
                for key, item in lookup.items()
            ],
            levels,
        )
        if (minimum_level or platform_only) and not explained["confirmed"]:
            continue
        matches.append(
            CandidateMatch(
                public_id,
                display_name,
                explained["confirmed"],
                explained["missing"],
                [lookup[item["id"]] for item in explained["evidence"]],
            )
        )
    matches.sort(key=lambda match: (-len(match.confirmed), match.public_id))
    paginator = Paginator(matches, page_size)
    try:
        page = paginator.page(page_number)
    except EmptyPage as exc:
        raise NotFound() from exc

    issuers = {
        item["issuer_organization"]
        for match in page.object_list
        for item in match.evidence
        if item["issuer_organization"] is not None
    }
    high_volume = high_volume_employers(
        subjects,
        issuers,
        since=now - timedelta(days=settings.RECRUITING_ISSUER_WINDOW_DAYS),
        now=now,
        threshold=settings.RECRUITING_ISSUER_MAX_CONFIRMATIONS,
    )
    expiring_on = now + timedelta(days=settings.RECRUITING_EVIDENCE_EXPIRING_DAYS)
    lab_slugs = published_training_slugs(
        {
            item["template_version_id"]
            for match in page.object_list
            for item in match.evidence
            if item["issuer_type"] == "platform" and item["template_version_id"] is not None
        }
    )
    offer_ids = {
        item["employer_offer_id"]
        for match in page.object_list
        for item in match.evidence
        if item["employer_offer_id"] is not None
    }
    employer_assignments = dict(
        EmployerOffer.objects.filter(
            pk__in=offer_ids, assignment__task_id__in=company_tasks(actor).values("id")
        ).values_list("id", "assignment_id")
    )
    results = []
    for match in page.object_list:
        platform_skills = platform_covered_skills(match.evidence)
        results.append(
            {
                "profile_id": match.public_id,
                "display_name": match.display_name,
                "confirmed": match.confirmed,
                "missing": match.missing,
                "evidence": [
                    {
                        "skill_slug": item["skill_slug"],
                        "confirmed_level": item["confirmed_level"],
                        "issuer_type": item["issuer_type"],
                        "issuer_organization": item["issuer_organization"],
                        "issuer_organization_name": item["issuer_organization_name"],
                        "valid_until": item["valid_until"],
                        "employer_task_title": item["employer_task_title"],
                        "verification_path": f"/verify/{item['id']}",
                        "assignment_path": assignment_path(item, lab_slugs, employer_assignments),
                        "expiring_soon": item["valid_until"] <= expiring_on,
                        "needs_attention": (
                            item["issuer_organization"] in high_volume
                            and item["skill_slug"] not in platform_skills
                        ),
                    }
                    for item in match.evidence
                ],
            }
        )
    record_candidate_matching(actor, job_id, [match.public_id for match in page.object_list])
    return {
        "job_title": job.content["title"],
        "required_skills": required,
        "count": paginator.count,
        "page": page.number,
        "pages": paginator.num_pages,
        "results": results,
    }
