import uuid

from contexts.audit.models import AuditEntry


def record(actor: uuid.UUID, action: str, target_type: str, target: object, reason: str) -> None:
    AuditEntry.objects.create(
        actor_id=actor, action=action, target_type=target_type, target_id=str(target), reason=reason
    )


def record_candidate_matching(
    actor: uuid.UUID, job_id: uuid.UUID, profile_ids: list[uuid.UUID]
) -> None:
    AuditEntry.objects.bulk_create(
        [
            AuditEntry(
                actor_id=actor,
                action="candidate_search_viewed",
                target_type="job",
                target_id=str(job_id),
                reason="recruiting",
            ),
            *(
                AuditEntry(
                    actor_id=actor,
                    action="candidate_match_viewed",
                    target_type="candidate_profile",
                    target_id=str(profile_id),
                    reason=str(job_id),
                )
                for profile_id in profile_ids
            ),
        ]
    )
