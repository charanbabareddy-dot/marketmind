"""
HELPERS: logging, retries, KPI metrics and the report template.
These are plain Python functions (no LLM), so they are easy to unit test.
"""

import logging
import time
from pathlib import Path

LOW_QUALITY_DOMAINS = ["reddit.com", "youtube.com", "facebook.com", "linkedin.com",
                       "instagram.com", "quora.com", "medium.com", "scribd.com",
                       "x.com", "twitter.com"]


# ---------- LOGGING ----------
def setup_logging(run_dir: Path) -> logging.Logger:
    """Log to the terminal AND to outputs/run_<id>/run.log."""
    log = logging.getLogger("crewai_gtm")
    log.setLevel(logging.INFO)
    log.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for handler in (logging.StreamHandler(), logging.FileHandler(run_dir / "run.log")):
        handler.setFormatter(fmt)
        log.addHandler(handler)
    return log


# ---------- RETRIES ----------
def with_retry(fn, step_name: str, tries: int = 3, base_wait: int = 5):
    """Run fn(). If it fails (API error, rate limit), wait and try again.
    Waits 5s, then 10s (exponential backoff). PDF risk: "API rate limits"."""
    log = logging.getLogger("crewai_gtm")
    for attempt in range(1, tries + 1):
        try:
            return fn()
        except Exception as exc:
            log.warning("%s failed (attempt %s/%s): %s", step_name, attempt, tries, exc)
            if attempt == tries:
                raise
            time.sleep(base_wait * 2 ** (attempt - 1))


# ---------- KPI METRICS ----------
def host_of(url: str) -> str:
    """'https://www.scaler.com/academy/' -> 'scaler.com'"""
    return (url or "").split("://")[-1].split("/")[0].removeprefix("www.")


def has_link(e: dict) -> bool:
    return str(e.get("url", "")).startswith("http")


def compute_metrics(plan: dict, evidence: list[dict]) -> dict:
    """Same KPI rules as the n8n version, so the two can be compared."""
    with_url = [e for e in evidence if has_link(e)]

    # Source quality: judged by the real domain, not by the LLM's own label
    top_tier = [e for e in with_url
                if not any(host_of(e["url"]).endswith(d) for d in LOW_QUALITY_DOMAINS)]

    # Question coverage: questions given to the Research Agent vs questions answered
    questions = [q for t in plan.get("tasks", []) if "Research" in t.get("agent", "")
                 for q in t.get("questions", [])]
    if not questions:  # fallback if the plan has no questions
        questions = list({e.get("question", "").strip() for e in evidence})
    answered = {e.get("question", "").strip() for e in with_url
                if "insufficient" not in e.get("finding", "").lower()}
    n_answered = min(len(answered), len(questions))

    pct = lambda part, whole: round(part / whole * 100) if whole else 0
    return {
        "evidence_items": len(evidence),
        "coverage_pct": pct(len(with_url), len(evidence)),
        "questions_total": len(questions),
        "questions_answered": n_answered,
        "question_coverage_pct": pct(n_answered, len(questions)),
        "top_tier_pct": pct(len(top_tier), len(with_url)),
    }


def estimate_cost(tokens_in: int, tokens_out: int, price_in: float, price_out: float) -> float:
    """Cost in USD from REAL token counts reported by CrewAI."""
    return round(tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out, 4)


# ---------- REPORT TEMPLATE ----------
def build_report(state) -> str:
    """Head Planner as documenter: one fixed template for every run."""
    ev_lines = []
    for e in state.evidence.get("evidence", []):
        ev_lines.append(
            f"{e['evidence_id']} | {e['task_id']} | {e['finding']}\n"
            f"   Source: {e.get('source_title', '')} ({e.get('source_type', '')})\n"
            f"   {e.get('url', '')}\n   Accessed: {e.get('accessed_at', '')}")
    m = state.metrics
    return "\n".join([
        "MARKET RESEARCH AND GO-TO-MARKET PLAN (CrewAI)",
        f"Run ID: {state.run_id}",
        "",
        "1. PROJECT BRIEF", state.brief, "",
        "2. RESEARCH PLAN (Head Planner)",
        "\n".join(f"{t['task_id']} ({t['agent']}): {t['objective']}\n" +
                  "\n".join(f"   - {q}" for q in t.get("questions", []))
                  for t in state.plan.get("tasks", [])), "",
        "3. RESEARCH EVIDENCE (Research Agent)", "\n\n".join(ev_lines), "",
        "4. MARKET AND COMPETITOR ANALYSIS (Analyst Agent)", state.analysis, "",
        "5. GO-TO-MARKET STRATEGY (Strategy Agent)", state.strategy, "",
        "6. RUN METRICS",
        f"Evidence items: {m.get('evidence_items')}",
        f"Evidence with source link: {m.get('coverage_pct')}%",
        f"Research questions answered with a source: {m.get('question_coverage_pct')}% "
        f"({m.get('questions_answered')} of {m.get('questions_total')})",
        f"Primary or top-tier sources (by domain): {m.get('top_tier_pct')}%",
        f"Latency: {m.get('latency_sec')} seconds",
        f"Tokens (reported by CrewAI): {m.get('tokens_in')} in, {m.get('tokens_out')} out",
        f"Cost: ${m.get('cost_usd')}",
        f"Time per step (s): {m.get('step_seconds')}",
    ])
