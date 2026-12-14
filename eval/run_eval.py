"""Evaluate deterministic refund rules against labelled scenarios.

Usage: python eval/run_eval.py
Writes eval/report.json and eval/report.md. Exits non-zero on any failure.
This evaluates the rules only. It does not evaluate LLM explanation quality.
"""

import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.main import evaluate_refund  # noqa: E402


def main() -> int:
    data = json.loads((ROOT / "eval" / "scenarios.json").read_text())
    scenarios = data["scenarios"]
    failures = []
    by_category = defaultdict(lambda: {"total": 0, "passed": 0})

    for scenario in scenarios:
        result = evaluate_refund(scenario["order"], scenario["reason"])
        status_ok = result["status"] == scenario["expected_status"]
        flags_ok = sorted(result["risk_flags"]) == sorted(scenario["expected_flags"])
        by_category[scenario["category"]]["total"] += 1
        if status_ok and flags_ok:
            by_category[scenario["category"]]["passed"] += 1
        else:
            failures.append(
                {
                    "id": scenario["id"],
                    "category": scenario["category"],
                    "expected_status": scenario["expected_status"],
                    "actual_status": result["status"],
                    "expected_flags": scenario["expected_flags"],
                    "actual_flags": result["risk_flags"],
                }
            )

    total = len(scenarios)
    passed = total - len(failures)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_scenarios": total,
        "passed": passed,
        "failed": len(failures),
        "accuracy": round(passed / total, 4) if total else None,
        "by_category": dict(sorted(by_category.items())),
        "failure_categories": dict(Counter(f["category"] for f in failures)),
        "failures": failures,
        "scope": "Deterministic rules only. LLM explanation quality is not evaluated.",
    }
    (ROOT / "eval" / "report.json").write_text(json.dumps(report, indent=2) + "\n")

    lines = [
        "# ReturnGuard rule evaluation",
        "",
        f"Generated: {report['generated_at']}",
        "",
        f"- Scenarios: {total}",
        f"- Passed: {passed}",
        f"- Failed: {len(failures)}",
        f"- Accuracy: {report['accuracy']:.1%}" if total else "- Accuracy: n/a",
        "",
        "| Category | Passed | Total |",
        "|---|---:|---:|",
    ]
    for category, counts in report["by_category"].items():
        lines.append(f"| {category} | {counts['passed']} | {counts['total']} |")
    lines += ["", "Scope: deterministic rules only. "
              "LLM explanation quality is not evaluated.", ""]
    if failures:
        lines.append("## Failures")
        lines.append("")
        for failure in failures:
            lines.append(
                f"- {failure['id']} ({failure['category']}): expected "
                f"{failure['expected_status']} {failure['expected_flags']}, got "
                f"{failure['actual_status']} {failure['actual_flags']}"
            )
        lines.append("")
    (ROOT / "eval" / "report.md").write_text("\n".join(lines))

    print(f"Eval: {passed}/{total} passed, accuracy {report['accuracy']:.1%}")
    for category, counts in report["by_category"].items():
        print(f"  {category}: {counts['passed']}/{counts['total']}")
    if failures:
        print(f"Failures: {len(failures)} (see eval/report.md)")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
