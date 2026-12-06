"""Create demo actors and an open vacancy in the disposable acceptance database."""

import json
import uuid

from django.db import transaction
from django.utils import timezone

from contexts.identity.models import Identity, StaffAssignment, User
from contexts.identity.services import create_session
from contexts.jobs.access import set_job_access
from contexts.jobs.api.serializers import JobContentSerializer
from contexts.jobs.models import Job, JobChange
from contexts.orgs.models import Organization, OrgMembership


def seed() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:12]

    def actor(role: str) -> User:
        user = User.objects.create()
        Identity.objects.create(
            user=user,
            email_normalized=f"booking-{role}-{suffix}@example.invalid",
            verified_at=timezone.now(),
        )
        return user

    with transaction.atomic():
        staff, reviewer, owner, lead, outsider = (
            actor(role) for role in ("staff", "reviewer", "owner", "qa-lead", "outsider")
        )
        StaffAssignment.objects.create(user=staff)
        company = Organization.objects.create(name=f"Booking QA {suffix}", is_verified=True)
        other = Organization.objects.create(name=f"Outside QA {suffix}", is_verified=True)
        OrgMembership.objects.create(organization=company, user_id=owner.id, role="owner")
        OrgMembership.objects.create(organization=company, user_id=lead.id, role="member")
        OrgMembership.objects.create(organization=other, user_id=outsider.id, role="owner")
        serializer = JobContentSerializer(
            data={
                "title": f"Booking QA {suffix}",
                "level": "intern",
                "work_format": "remote",
                "employment": "internship",
                "application_policy": "open",
                "required_skills": ["requirements-analysis"],
                "required_skill_levels": {"requirements-analysis": "beginner"},
                "languages": ["Uzbek"],
            }
        )
        serializer.is_valid(raise_exception=True)
        job = Job.objects.create(
            organization_id=company.id, state=Job.State.PUBLISHED, content=serializer.validated_data
        )
        JobChange.objects.create(
            job=job,
            revision=job.revision,
            actor_user_id=owner.id,
            state=job.state,
            content=job.content,
        )
        set_job_access(owner.id, job.id, lead.id, "qa_lead")
        return {
            "job_id": str(job.id),
            "job_title": job.content["title"],
            "reviewer_id": str(reviewer.id),
            **{
                role: create_session(user)[1]
                for role, user in (
                    ("staff", staff),
                    ("reviewer", reviewer),
                    ("lead", lead),
                    ("outsider", outsider),
                )
            },
        }


print(json.dumps(seed()))
