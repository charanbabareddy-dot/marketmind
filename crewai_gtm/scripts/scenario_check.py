"""
SCENARIO TEST: fixed brief -> "golden" expected output
------------------------------------------------------
PDF: "Scenario tests: Fixed briefs with golden expected outputs".

Market facts change every day, so the golden output cannot be exact text.
Instead the golden output is the REQUIRED CONTENT every final report must have
(the deliverables listed in the PDF). This script checks each report for them.

Works for both implementations:
  n8n:    Google Doc downloaded as .txt   (docs/n8n-runs/*.txt)
  CrewAI: outputs/run_<id>/05_final_report.md

Usage:
  uv run python scripts/scenario_check.py ../docs/n8n-runs/*.txt outputs/run_*/05_final_report.md
"""

import re
import sys
from pathlib import Path

# Golden checklist: (name shown in the result, regex that must appear in the report)
GOLDEN = [
    ("Research plan with tasks T001 to T004", r"T001[\s\S]*T004"),
    ("Evidence with IDs (E001...)", r"\bE00?1\b"),
    ("Evidence with source links", r"https?://"),
    ("Evidence with access dates", r"Accessed: ?\d{4}-\d{2}-\d{2}"),
    ("Competitor comparison table", r"competitor[\s\S]{0,200}\|"),
    ("Pricing matrix", r"pricing matrix"),
    ("SWOT", r"\bSWOT\b"),
    ("4P analysis", r"\b4P\b"),
    ("7P analysis", r"\b7P\b"),
    ("ICPs (ideal customer profiles)", r"\bICPs?\b|ideal customer"),
    ("Value proposition", r"value proposition"),
    ("Messaging", r"messaging"),
    ("Channels", r"channels?"),
    ("Launch plan MVP > Pilot > Beta > Scale", r"MVP[\s\S]*Pilot[\s\S]*Beta[\s\S]*Scale"),
    ("Risks and mitigations", r"risks?[\s\S]{0,40}mitigation"),
    ("Assumptions labelled", r"assumption"),
    ("Run metrics (logging, latency, cost)", r"RUN METRICS[\s\S]*Latency[\s\S]*[Cc]ost"),
]


def check(path: Path):
    text = path.read_text(errors="ignore")
    results = [(name, bool(re.search(rx, text, re.I))) for name, rx in GOLDEN]
    passed = sum(ok for _, ok in results)
    return results, passed


def main(paths):
    total_pass = total_checks = 0
    for p in map(Path, paths):
        results, passed = check(p)
        total_pass += passed
        total_checks += len(results)
        label = p.parent.name if p.suffix == ".md" else p.name
        print(f"\n{label}: {passed}/{len(results)} golden checks passed")
        for name, ok in results:
            if not ok:
                print(f"   MISSING: {name}")
    if total_checks:
        print(f"\nOVERALL: {total_pass}/{total_checks} ({round(total_pass / total_checks * 100)}%)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1:])