"""
KPI EVALUATION ACROSS RUNS (works for BOTH n8n and CrewAI outputs)
-----------------------------------------------------------------
Checks two PDF KPIs that need more than one run or real HTTP checks:

  1. Broken links  (target 0%):  every evidence URL is requested.
  2. Reproducibility (target >= 80% consistent facts): the same brief is run
     several times, and we measure how many sources and numbers repeat.

Input files:
  - n8n:    Google Doc downloaded as .txt  (docs/n8n-runs/run1.txt ...)
  - CrewAI: outputs/run_<id>/02_research_evidence.json

Usage:
  uv run python scripts/evaluate_runs.py ../docs/n8n-runs/*.txt
  uv run python scripts/evaluate_runs.py outputs/run_*/02_research_evidence.json
"""

import itertools
import json
import re
import sys
import urllib.request
from pathlib import Path

NUMBER = re.compile(r"\d+(?:\.\d+)?\s?(?:%|lakh|lakhs|crore|billion|million|bn)", re.I)


def load_run(path: Path) -> dict:
    """Return the URLs and the key numbers (like '27.94%') found in one run."""
    if path.suffix == ".json":
        ev = json.loads(path.read_text()).get("evidence", [])
        urls = [e.get("url", "") for e in ev]
        text = " ".join(e.get("finding", "") for e in ev)
    else:  # n8n Google Doc as .txt: only read the evidence section
        full = path.read_text(errors="ignore")
        section = full.split("3. RESEARCH EVIDENCE")[-1].split("4. MARKET AND COMPETITOR")[0]
        urls = re.findall(r"https?://\S+", section)
        text = section
    urls = {u.rstrip(").,") for u in urls if u.startswith("http")}
    numbers = {n.lower().replace(" ", "") for n in NUMBER.findall(text)}
    return {"urls": urls, "numbers": numbers}


def check_link(url: str) -> str:
    """ok / blocked (site refuses bots, 401/403/429) / broken (404, 5xx, no answer)."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return "ok" if resp.status < 400 else "broken"
    except urllib.error.HTTPError as e:
        return "blocked" if e.code in (401, 403, 429) else "broken"
    except Exception:
        return "broken"


def overlap(a: set, b: set) -> float:
    """Share of items that appear in both runs (Jaccard similarity)."""
    return len(a & b) / len(a | b) * 100 if (a | b) else 100.0


def main(paths):
    runs = {p.name if p.suffix == ".txt" else p.parent.name: load_run(p) for p in map(Path, paths)}

    # ---- 1. Broken links ----
    all_urls = sorted(set().union(*(r["urls"] for r in runs.values())))
    results = {u: check_link(u) for u in all_urls}
    broken = [u for u, s in results.items() if s == "broken"]
    blocked = [u for u, s in results.items() if s == "blocked"]
    print(f"\nLINK CHECK: {len(all_urls)} unique URLs")
    print(f"  ok: {len(all_urls) - len(broken) - len(blocked)}  blocked by site: {len(blocked)}  broken: {len(broken)}")
    print(f"  Broken links: {round(len(broken) / len(all_urls) * 100) if all_urls else 0}% (target 0%)")
    for u in broken:
        print("   BROKEN:", u)

    # ---- 2. Reproducibility ----
    if len(runs) > 1:
        print("\nREPRODUCIBILITY (pairs of runs)")
        url_scores, num_scores = [], []
        for (n1, r1), (n2, r2) in itertools.combinations(runs.items(), 2):
            u, n = overlap(r1["urls"], r2["urls"]), overlap(r1["numbers"], r2["numbers"])
            url_scores.append(u)
            num_scores.append(n)
            print(f"  {n1} vs {n2}: same sources {u:.0f}%, same key numbers {n:.0f}%")
        print(f"  AVERAGE: same sources {sum(url_scores)/len(url_scores):.0f}%, "
              f"same key numbers {sum(num_scores)/len(num_scores):.0f}% (target 80%)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1:])
