"""
THE CREWAI FLOW: one step per agent, with hand-offs
---------------------------------------------------

  brief -> [1 plan_research]   Head Planner    -> plan (JSON)
        -> [2 collect_evidence] Research Agent  -> evidence (JSON) via MCP + SerpAPI
        -> [3 analyze]          Analyst Agent   -> tables, SWOT, 4P, 7P
        -> [4 build_strategy]   Strategy Agent  -> GTM plan
        -> [5 write_document]   Head Planner as documenter -> files + Google Doc + PDF

@start() marks the first step. @listen(x) means "run after step x finishes".
The shared FlowState carries every output from one agent to the next
(this is the "hand-off" the PDF asks for).
"""

import json
import os
import time
import uuid
from pathlib import Path

import yaml
from crewai import LLM, Agent, Crew, Process, Task
from crewai.flow.flow import Flow, listen, start
from dotenv import load_dotenv
from pydantic import BaseModel

from crewai_gtm.google_docs import export_to_google_docs
from crewai_gtm.models import EvidenceSet, ResearchPlan
from crewai_gtm.tools.mcp_research_tool import MCPResearchTool
from crewai_gtm.utils import build_report, compute_metrics, estimate_cost, setup_logging, with_retry

load_dotenv()

BASE = Path(__file__).parent
PROJECT_ROOT = BASE.parents[1]
AGENTS = yaml.safe_load((BASE / "config" / "agents.yaml").read_text())
TASKS = yaml.safe_load((BASE / "config" / "tasks.yaml").read_text())

MODEL = os.getenv("MODEL", "gemini/gemini-3.5-flash-lite")
PRICE_IN = float(os.getenv("PRICE_IN_PER_M", "0.30"))
PRICE_OUT = float(os.getenv("PRICE_OUT_PER_M", "2.50"))


class FlowState(BaseModel):
    """Everything the agents pass to each other, plus run tracking."""
    brief: str = ""
    run_id: str = ""
    run_dir: str = ""
    started_at: float = 0.0
    plan: dict = {}
    evidence: dict = {}
    analysis: str = ""
    strategy: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    step_seconds: dict = {}
    metrics: dict = {}
    doc_url: str = ""
    report_path: str = ""


class MarketResearchFlow(Flow[FlowState]):

    # Optional: the chatbot sets this to show live progress messages
    on_step = None

    def _notify(self, step):
        """Send a progress message to the UI. A UI problem must never stop the run."""
        if self.on_step:
            try:
                self.on_step(step)
            except Exception as exc:
                self.log.warning("Progress display failed (run continues): %s", exc)

    # ---------- shared helper: run ONE agent on ONE task ----------
    def _run_agent(self, step, agent_key, task_key, inputs, tools=None, output_model=None):
        self._notify(step)
        self.log.info("=== %s started ===", step)
        t0 = time.time()

        llm = LLM(model=MODEL, temperature=0.2)  # low temperature = more repeatable runs
        agent = Agent(**AGENTS[agent_key], llm=llm, tools=tools or [],
                      max_iter=12, verbose=True)
        task = Task(**TASKS[task_key], agent=agent, output_pydantic=output_model)
        crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=True)

        # Retry the whole step up to 3 times if the API fails
        result = with_retry(lambda: crew.kickoff(inputs=inputs), step)

        # Cost tracking: real token counts reported by CrewAI
        usage = getattr(result, "token_usage", None)
        if usage:
            self.state.tokens_in += getattr(usage, "prompt_tokens", 0) or 0
            self.state.tokens_out += getattr(usage, "completion_tokens", 0) or 0

        seconds = round(time.time() - t0, 1)
        self.state.step_seconds[step] = seconds
        self.log.info("=== %s finished in %ss ===", step, seconds)
        return result

    def _save(self, name: str, content):
        """Keep every interim output (PDF: 'retain interim outputs')."""
        path = Path(self.state.run_dir) / name
        path.write_text(content if isinstance(content, str) else json.dumps(content, indent=2))
        return path

    # ---------- STEP 1: Head Planner ----------
    @start()
    def plan_research(self):
        self.state.run_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        run_dir = PROJECT_ROOT / "outputs" / f"run_{self.state.run_id}"
        run_dir.mkdir(parents=True, exist_ok=True)
        self.state.run_dir = str(run_dir)
        self.state.started_at = time.time()
        self.log = setup_logging(run_dir)
        self.log.info("Run %s | model %s | brief: %s", self.state.run_id, MODEL, self.state.brief)

        result = self._run_agent("1 Head Planner", "head_planner", "planning_task",
                                 {"brief": self.state.brief}, output_model=ResearchPlan)
        self.state.plan = result.pydantic.model_dump()
        self._save("01_research_plan.json", self.state.plan)

    # ---------- STEP 2: Research Agent (MCP + SerpAPI) ----------
    @listen(plan_research)
    def collect_evidence(self):
        tool = MCPResearchTool()  # new tool = search counter starts at 0
        result = self._run_agent("2 Research Agent", "research_agent", "research_task",
                                 {"brief": self.state.brief,
                                  "plan": json.dumps(self.state.plan)},
                                 tools=[tool], output_model=EvidenceSet)
        self.state.evidence = result.pydantic.model_dump()
        self.log.info("Research used %s MCP searches", tool.call_count)
        self._save("02_research_evidence.json", self.state.evidence)

    # ---------- STEP 3: Analyst Agent ----------
    @listen(collect_evidence)
    def analyze(self):
        result = self._run_agent("3 Analyst Agent", "analyst_agent", "analysis_task",
                                 {"brief": self.state.brief,
                                  "evidence": json.dumps(self.state.evidence)})
        self.state.analysis = result.raw
        self._save("03_market_analysis.md", self.state.analysis)

    # ---------- STEP 4: Strategy Agent ----------
    @listen(analyze)
    def build_strategy(self):
        result = self._run_agent("4 Strategy Agent", "strategy_agent", "strategy_task",
                                 {"brief": self.state.brief, "analysis": self.state.analysis})
        self.state.strategy = result.raw
        self._save("04_gtm_strategy.md", self.state.strategy)

    # ---------- STEP 5: Head Planner as documenter ----------
    @listen(build_strategy)
    def write_document(self):
        self._notify("5 Writing document")
        s = self.state
        s.metrics = compute_metrics(s.plan, s.evidence.get("evidence", []))
        s.metrics.update({
            "run_id": s.run_id,
            "latency_sec": round(time.time() - s.started_at),
            "tokens_in": s.tokens_in,
            "tokens_out": s.tokens_out,
            "cost_usd": estimate_cost(s.tokens_in, s.tokens_out, PRICE_IN, PRICE_OUT),
            "step_seconds": s.step_seconds,
            "model": MODEL,
        })
        report = build_report(s)
        s.report_path = str(self._save("05_final_report.md", report))

        # Google Docs + PDF. A Docs failure must not lose the run, so it is caught.
        try:
            s.doc_url = with_retry(lambda: export_to_google_docs(
                f"GTM Plan (CrewAI) - Run {s.run_id}", report,
                pdf_path=Path(s.run_dir) / "05_final_report.pdf"), "Google Docs export")
        except Exception as exc:
            self.log.error("Google Docs export failed: %s", exc)
        s.metrics["google_doc_url"] = s.doc_url
        self._save("metrics.json", s.metrics)
        self.log.info("[RUN SUMMARY] %s", json.dumps(s.metrics))
        return s.metrics


def run_flow(brief: str, on_step=None) -> MarketResearchFlow:
    """Start the whole flow for one brief. Returns the finished flow (state inside)."""
    flow = MarketResearchFlow()
    flow.on_step = on_step
    flow.kickoff(inputs={"brief": brief})
    return flow