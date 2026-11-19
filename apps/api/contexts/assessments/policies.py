import uuid

from contexts.assessments.models import ReviewAssignment, Submission


def owns_submission(submission: Submission, actor: uuid.UUID) -> bool:
    return submission.owner_id == actor


def may_review(assignment: ReviewAssignment, actor: uuid.UUID) -> bool:
    return assignment.reviewer_id == actor and assignment.version.submission.owner_id != actor
