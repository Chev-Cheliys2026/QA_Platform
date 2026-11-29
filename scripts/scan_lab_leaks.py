import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

FORBIDDEN_NAMES = {
    "oracle_id",
    "expected_state",
    "expected_behavior",
    "trigger_signature",
    "grading_policy",
    "matching_rule",
    "matched_defect_id",
    "severity_reference",
    "remediation",
}


def oracle_values(fixture: Path) -> set[str]:
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    values: set[str] = set()
    for record in payload:
        if record.get("model") != "labs.labdefect":
            continue
        fields = record["fields"]
        values.add(str(fields["code"]))
        values.add(str(fields["oracle_id"]))
        values.add(str(fields["remediation"]))
        values.add(json.dumps(fields["expected_state"], sort_keys=True))
        values.add(json.dumps(fields["trigger_signature"], sort_keys=True))
    return values


def scan_text(label: str, text: str, values: set[str]) -> list[str]:
    folded = text.casefold()
    findings = [name for name in FORBIDDEN_NAMES if name.casefold() in folded]
    findings.extend(value for value in values if value and value.casefold() in folded)
    findings.extend(match.group(0) for match in re.finditer(r"\bLD-\d{2}\b", text, re.I))
    return [f"{label}: {finding}" for finding in sorted(set(findings))]


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan Shop Lab browser assets and API contract.")
    parser.add_argument("--bundle", type=Path, default=Path("labs/shop-lab/public"))
    parser.add_argument("--openapi", type=Path, default=Path("apps/api/openapi.yaml"))
    parser.add_argument(
        "--fixture", type=Path, action="append"
    )
    parser.add_argument("--skip-runtime", action="store_true")
    args = parser.parse_args()
    fixtures = args.fixture or sorted(Path("apps/api/fixtures/demo").glob("labs_s*.json"))
    values = set().union(*(oracle_values(fixture) for fixture in fixtures))
    findings: list[str] = []
    for path in args.bundle.rglob("*"):
        if path.is_file() and path.suffix in {".html", ".js", ".css", ".map"}:
            findings.extend(scan_text(str(path), path.read_text(encoding="utf-8"), values))
    findings.extend(
        scan_text(str(args.openapi), args.openapi.read_text(encoding="utf-8"), values)
    )
    if findings:
        print("Lab oracle leak scan failed:", file=sys.stderr)
        for finding in findings:
            print(f"- {finding}", file=sys.stderr)
        return 1
    if not args.skip_runtime:
        result = subprocess.run(
            [
                "docker",
                "compose",
                "run",
                "--rm",
                "api",
                "pytest",
                "-q",
                "tests/test_labs_s3.py",
                "-k",
                "api_responses_contain_no_oracle",
            ],
            check=False,
        )
        if result.returncode:
            return result.returncode
    scans = "bundle and API contract" if args.skip_runtime else "bundle, API contract, and runtime responses"
    print(f"Lab {scans} scan passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
