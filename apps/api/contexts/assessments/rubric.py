from collections.abc import Mapping

RUBRIC = "bug-report-v1"
WEIGHTS = {
    "reproduction": 25,
    "expected_actual": 20,
    "evidence": 15,
    "impact": 15,
    "environment": 10,
    "structure": 10,
    "professionalism": 5,
}


def advisory(report: Mapping[str, object], reproduced: bool) -> dict[str, int]:
    return {
        "reproduction": 5 * bool(report.get("preconditions")) + 10 * bool(report.get("steps")),
        "expected_actual": 15
        * (bool(report.get("expected")) and report.get("expected") != report.get("actual")),
        "evidence": 15 * reproduced,
        "impact": 10 * bool(report.get("impact")),
        "environment": 10 * (bool(report.get("environment")) and bool(report.get("build"))),
        "structure": 10 * bool(report.get("title")),
        "professionalism": 0,
    }


def score_band(total: int) -> str:
    if total < 60:
        return "fail"
    if total < 75:
        return "needs_revision"
    if total < 90:
        return "pass"
    return "excellent"


def needs_second_review(total: int, suggested: int) -> bool:
    return 70 <= total <= 79 or abs(total - suggested) > 15
