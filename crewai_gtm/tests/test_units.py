"""
UNIT TESTS with MOCKED tools (PDF: "Unit tests: mock inputs/outputs for tools
(SerpAPI, MCP, Docs)"). No API key, no internet and no MCP server needed.
Run with:  uv run pytest -v
"""

import json
from unittest.mock import MagicMock, patch

from crewai_gtm import google_docs
from crewai_gtm.tools.mcp_research_tool import MCPResearchTool
from crewai_gtm.utils import compute_metrics, estimate_cost, host_of, with_retry

# A fake search result, shaped exactly like our MCP server's answer
FAKE_SERPAPI_RESULT = json.dumps({
    "query": "scaler pricing", "accessed_at": "2026-12-19T08:00:00+00:00",
    "results": [{"title": "Scaler Academy", "snippet": "Fees ...",
                 "link": "https://www.scaler.com/academy/",
                 "accessed_at": "2026-12-19T08:00:00+00:00"}],
    "from_cache": False})


# ---------- MCP tool ----------
def test_mcp_tool_returns_search_results():
    """The tool passes the MCP/SerpAPI result back to the agent unchanged."""
    tool = MCPResearchTool()
    with patch.object(MCPResearchTool, "_call_mcp", return_value=None), \
         patch("crewai_gtm.tools.mcp_research_tool.run_async", return_value=FAKE_SERPAPI_RESULT):
        out = tool._run("scaler pricing")
    assert "scaler.com" in out
    assert tool.call_count == 1


def test_mcp_tool_stops_at_call_limit():
    """After 8 searches the tool refuses, so no extra API cost is possible."""
    tool = MCPResearchTool()
    tool.call_count = tool.max_calls
    out = tool._run("this must not reach SerpAPI")
    assert "LIMIT REACHED" in out


def test_mcp_tool_handles_server_down():
    """If the MCP server is down, the tool returns an error message, not a crash."""
    tool = MCPResearchTool()
    with patch("crewai_gtm.tools.mcp_research_tool.run_async",
               side_effect=ConnectionError("connection refused")):
        out = json.loads(tool._run("anything"))
    assert out["error"] == "MCP research request failed"


# ---------- Google Docs ----------
def test_docs_export_skipped_without_credentials(tmp_path, monkeypatch):
    """No credentials.json -> export is skipped safely and returns ''."""
    monkeypatch.setattr(google_docs, "CREDENTIALS", tmp_path / "missing.json")
    assert google_docs.export_to_google_docs("t", "text") == ""


def test_docs_export_with_mocked_google_api(tmp_path, monkeypatch):
    """Mocked Google API: the doc is created and the report text is inserted."""
    creds_file = tmp_path / "credentials.json"
    creds_file.write_text("{}")
    monkeypatch.setattr(google_docs, "CREDENTIALS", creds_file)
    monkeypatch.setattr(google_docs, "_get_creds", lambda: "fake-creds")

    docs = MagicMock()
    docs.documents().create().execute.return_value = {"documentId": "DOC123"}
    docs.documents().get().execute.return_value = {"body": {"content": [
        {"paragraph": {"elements": [{"textRun": {"content": "6. RUN METRICS"}}]}}]}}
    with patch("googleapiclient.discovery.build", side_effect=[docs, MagicMock()]):
        url = google_docs.export_to_google_docs("title", "6. RUN METRICS")
    assert url == "https://docs.google.com/document/d/DOC123/edit"


# ---------- Metrics (KPIs) ----------
PLAN = {"tasks": [
    {"task_id": "T001", "agent": "Research Agent", "questions": ["Q1", "Q2"]},
    {"task_id": "T004", "agent": "Analyst Agent", "questions": ["Q9"]}]}
EVIDENCE = [
    {"question": "Q1", "finding": "Market is $3.6B", "url": "https://www.scaler.com/x"},
    {"question": "Q2", "finding": "Evidence insufficient", "url": ""},
    {"question": "Q1", "finding": "Students said ...", "url": "https://www.reddit.com/r/x"},
]


def test_question_coverage_counts_only_research_questions():
    m = compute_metrics(PLAN, EVIDENCE)
    assert m["questions_total"] == 2          # Q9 belongs to the Analyst, not counted
    assert m["questions_answered"] == 1       # Q2 is "Evidence insufficient"
    assert m["question_coverage_pct"] == 50


def test_top_tier_judged_by_domain_not_llm_label():
    m = compute_metrics(PLAN, EVIDENCE)
    assert m["top_tier_pct"] == 50            # scaler.com ok, reddit.com not


def test_host_and_cost_helpers():
    assert host_of("https://www.scaler.com/academy/") == "scaler.com"
    assert estimate_cost(1_000_000, 100_000, 0.30, 2.50) == 0.55


def test_retry_succeeds_after_a_failure():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("rate limit")
        return "ok"
    assert with_retry(flaky, "test", base_wait=0) == "ok"
    assert calls["n"] == 2
