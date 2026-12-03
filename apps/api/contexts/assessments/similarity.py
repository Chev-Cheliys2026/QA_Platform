import re
import unicodedata
from collections.abc import Mapping
from fractions import Fraction

from django.conf import settings

from contexts.assessments.models import ReportSimilarity, Submission, SubmissionVersion

WORDS = re.compile(r"[^\W_]+", flags=re.UNICODE)
APOSTROPHES = str.maketrans("", "", "'’ʻʼ‘")
Shingle = tuple[str, str, str]


def report_shingles(report: Mapping[str, object]) -> set[Shingle]:
    steps = report.get("steps")
    fields = [report.get("title"), report.get("actual"), report.get("impact")]
    if isinstance(steps, list):
        fields.extend(steps)
    result: set[Shingle] = set()
    for field in fields:
        if isinstance(field, str):
            normalized = unicodedata.normalize("NFKC", field).casefold().translate(APOSTROPHES)
            words = WORDS.findall(normalized)
            result.update(zip(words, words[1:], words[2:], strict=False))
    return result


def similarity_score(left: set[Shingle], right: set[Shingle]) -> Fraction:
    union = left | right
    return Fraction(100 * len(left & right), len(union)) if union else Fraction(0)


def save_review_similarity(report: Submission, version: SubmissionVersion) -> None:
    shingles = report_shingles(version.payload)
    if len(shingles) < settings.REPORT_SIMILARITY_MIN_SHINGLES:
        return
    if ReportSimilarity.objects.filter(version=version).exists():
        return

    candidates = (
        SubmissionVersion.objects.filter(
            submission__template_version_id=report.template_version_id,
            reproductioncheck__isnull=False,
        )
        .exclude(submission__owner_id=report.owner_id)
        .order_by("-pk")
    )
    best_score = Fraction(0)
    best_version = None
    defect = (version.payload.get("area"), version.payload.get("requirement"))
    for candidate in candidates.iterator(chunk_size=200):
        other = report_shingles(candidate.payload)
        if len(other) < settings.REPORT_SIMILARITY_MIN_SHINGLES:
            continue
        same_defect = defect == (
            candidate.payload.get("area"),
            candidate.payload.get("requirement"),
        )
        threshold = (
            settings.REPORT_SIMILARITY_SAME_DEFECT
            if same_defect
            else settings.REPORT_SIMILARITY_THRESHOLD
        )
        score = similarity_score(shingles, other)
        if score >= threshold and score > best_score:
            best_version, best_score = candidate, score
            if best_score == 100:
                break
    if best_version is not None:
        ReportSimilarity.objects.create(
            version=version, matched_version=best_version, score=int(best_score)
        )
