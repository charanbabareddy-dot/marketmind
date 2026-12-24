# MarketMind: Multi-Agent Market Research and GTM Planner

**Four AI agents turn a one-paragraph business brief into an evidence-backed go-to-market plan in Google Docs, with a source link behind every fact.**
Built twice, in **n8n** and in **CrewAI**, both sharing one **MCP server** for web research.

[![Watch the live demo on YouTube](docs/images/thumbnail.jpg)](https://youtu.be/WSJlt1nK6Co)

▶️ **[Watch the live demo (9 min)](https://youtu.be/WSJlt1nK6Co)**

---

## Contents

1. [What it does](#what-it-does)
2. [Architecture](#architecture)
3. [Tech stack](#tech-stack)
4. [Screenshots](#screenshots)
5. [Quick start](#quick-start)
6. [Testing](#testing)
7. [Results](#results)
8. [n8n vs CrewAI](#n8n-vs-crewai)
9. [Engineering lessons](#engineering-lessons)
10. [Roadmap](#roadmap)
11. [Project structure](#project-structure)

---

## What it does

You give it a brief such as *"AI-powered interview preparation platform for engineering students in India. Research market size, customer pain points, competitor pricing and market gaps."*

About a minute later you get a structured plan in Google Docs (plus a PDF):

- **Research plan:** the questions that need answering, grouped into tasks
- **Evidence:** every finding with an ID (E001, E002 ...), a source link and the date it was accessed
- **Analysis:** competitor comparison table, pricing matrix, SWOT, 4P and 7P, market gaps
- **GTM plan:** ideal customer profiles, value proposition, messaging, pricing approach, channels, a launch plan (MVP, Pilot, Beta, Scale), KPIs and risks
- **Run metrics:** question coverage, source quality, latency and cost

**The rule for every agent: no source, no claim.** If no reliable source exists, the agent writes "Evidence insufficient" instead of guessing, and anything not backed by evidence is labelled *(assumption)*.

---

## Architecture

```mermaid
flowchart LR
    B[Business brief] --> HP[Head Planner<br/>orchestrator]
    HP -->|research plan JSON| RA[Research Agent]
    RA <-->|research_query| MCP[MCP server<br/>cache, retries, timestamps]
    MCP <--> S[SerpAPI<br/>Google results]
    RA -->|evidence JSON| AA[Analyst Agent]
    AA -->|tables, SWOT, 4P, 7P| SA[Strategy Agent]
    SA -->|GTM plan| DOC[Head Planner<br/>documenter]
    DOC --> GD[Google Doc + PDF]

    classDef box fill:#E3EAF5,stroke:#1E3A8A,color:#0B1F4D;
    classDef hi fill:#F5A524,stroke:#0B1F4D,color:#0B1F4D;
    class B,RA,AA,SA,MCP,S box;
    class HP,DOC,GD hi;
```

| Agent | Question it answers | Output |
|---|---|---|
| **Head Planner** | What must we find out? | Research plan JSON: market, customer and competitor tasks (Research Agent) + opportunity analysis (Analyst) |
| **Research Agent** | What does the evidence say? | Evidence JSON with ID, finding, snippet, source, URL, access date |
| **Analyst Agent** | What does it mean? | Competitor table, pricing matrix, SWOT, 4P, 7P, gaps |
| **Strategy Agent** | What should we do? | ICPs, messaging, channels, launch plan, KPIs, risks |
| **Head Planner (documenter)** | Put it together | One fixed-template report, exported to Google Docs and PDF |

The documenter is plain code, not an LLM, so the report layout is identical on every run.

**MCP server (`mcp-server/server.py`):** one tool, `research_query`, used by both versions.
- **Cache:** the same query is answered from disk, with no new API call
- **Retries:** 3 attempts with exponential backoff
- **Timestamps:** every result records when it was accessed
- **Cost cap:** at most 8 searches per run (enforced in the CrewAI tool, and in the n8n prompt)

---

## Tech stack

| Layer | Tools |
|---|---|
| Agents | CrewAI (Flows, YAML agents and tasks, Pydantic outputs), n8n AI Agent nodes |
| Model | Google Gemini (`gemini-3.5-flash-lite`) |
| Tools | MCP (Python SDK, FastMCP, streamable HTTP), SerpAPI |
| Output | Google Docs API, Google Drive API (PDF export) |
| UI | Streamlit chatbot |
| Tooling | uv, pytest |

---

## Screenshots

| n8n workflow | CrewAI chatbot |
|---|---|
| ![n8n workflow](docs/images/n8n-workflow.jpg) | ![CrewAI chatbot](docs/images/crewai-chatbot.jpg) |

| MCP server: live searches | Google Doc with run metrics |
|---|---|
| ![MCP server searches](docs/images/mcp-server-searches.jpg) | ![Google Doc metrics](docs/images/google-doc-metrics.jpg) |

---

## Quick start

**You need:** Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node.js (for n8n), a SerpAPI key, a Gemini API key, and a Google Cloud project with the Google Docs API and Google Drive API enabled.

### 1. MCP server (needed by both versions)
```bash
cd mcp-server
cp .env.example .env          # add your SERPAPI_API_KEY
uv run server.py              # → http://127.0.0.1:3001/mcp
```

### 2. CrewAI version
```bash
cd crewai_gtm
cp .env.example .env          # add your GEMINI_API_KEY
uv sync
uv run streamlit run app.py   # chatbot at http://localhost:8501
# or in the terminal:
uv run run_flow
```
For Google Docs export, create an OAuth client of type **Desktop app**, download it as `crewai_gtm/credentials.json`, and log in once in the browser on the first run.

### 3. n8n version
```bash
npm install -g n8n
n8n start                     # → http://localhost:5678
```
Import `n8n/marketmind-workflow.json`, add a **Google Gemini** credential and a **Google Docs OAuth2** credential, select them in the model and Docs nodes, then click **Execute workflow**.

> **Secrets:** API keys live only in `.env` files. `.env`, `credentials.json` and `token.json` are in `.gitignore`.

---

## Testing

```bash
cd crewai_gtm
uv run pytest -v                                   # unit tests, mocked MCP, SerpAPI and Google Docs
uv run python scripts/scenario_check.py outputs/run_*/05_final_report.md   # every report has all required sections
uv run python scripts/evaluate_runs.py outputs/run_*/02_research_evidence.json   # broken links + run-to-run consistency
```

| Test | What it checks |
|---|---|
| Unit tests (9) | MCP result pass-through, the 8-search limit, MCP server down, Docs export with a mocked Google API, coverage and source-quality metrics, cost formula, retries |
| Scenario check (17 checks per report) | Research plan, evidence IDs, links, access dates, competitor table, pricing matrix, SWOT, 4P, 7P, ICPs, value proposition, messaging, channels, launch plan, risks, labelled assumptions, run metrics |
| Link check | Every cited URL is requested; broken vs blocked-by-site |
| Consistency check | How many sources and key numbers repeat across runs of the same brief |
| MCP with curl | `initialize` → `tools/list` → `tools/call research_query` |

---

## Results

Results change from run to run, because live web search returns different pages each time. Typical ranges across repeated runs of the same brief:

| Metric | Typical range |
|---|---|
| Brief to finished plan | about 35 seconds to 3 minutes |
| Research questions answered with a source | about 45% to 90% |
| Sources from primary or top-tier sites | about 40% to 100% |
| Cost per run | about 2 to 3 US cents |
| Broken links | 0 in the link checks |
| Report structure checks | all required sections present in every report |

Neither version was consistently faster or more complete: in some runs n8n answered more questions, in others CrewAI did.

**Known weak spot:** the Research Agent writes new search queries on every run, so two runs of the same brief often cite different sources. The report structure stays the same; the facts found do not. See the [Roadmap](#roadmap).

---

## n8n vs CrewAI

| | n8n | CrewAI |
|---|---|---|
| Build style | Visual nodes, prompts inside nodes, JavaScript for the documenter | Python, YAML agents and tasks, Pydantic models |
| Hand-offs | Node to node | Flow state with `@start` / `@listen`, one step per agent |
| Structured output | Prompt asks for JSON, a safe parser reads it | Pydantic models enforce the JSON shape |
| Cost tracking | Estimated from text length | Real token counts from CrewAI |
| Retries | Node setting "Retry On Fail" | `with_retry` around every agent step |
| Logging | Executions list + run summary log | `run.log`, `metrics.json` and interim files per run |
| Testing | Execute Node per node | Unit tests with mocks, scenario and link scripts |
| Interface | n8n editor | Streamlit chatbot |
| Best for | Fast visual prototypes, easy for non-developers to edit | Production work that needs tests and measurement |

---

## Engineering lessons

| Problem | What I changed |
|---|---|
| The model labelled a LinkedIn post as a "top-tier" source | Source quality is judged by the real domain of each link, not by the model's own label |
| The Research Agent wrote 4 evidence items for 9 questions | The prompt now works in 4 steps: list the required questions, plan the searches, write 1 or 2 items per question, check every question is covered |
| The model sometimes wrapped JSON in extra text, so parsing failed | A safe parser reads from the first `{` to the last `}` |
| MCP Python SDK v2 renamed `FastMCP` | Pinned `mcp<2` |
| A retired Gemini model returned 404 | Switched to `gemini-3.5-flash-lite` |
| A larger "thinking" model hung for minutes in the tool loop | Kept the small, fast model: speed and cost over depth |
| The Streamlit chatbot crashed when CrewAI ran steps in background threads | Attached Streamlit's script context to the worker thread and made progress updates non-fatal |
| An n8n run finished without calling the search tool at all | The research prompt now requires the tool for every required question, and coverage is measured on every run |

---

## Roadmap

- **Consistency:** fixed search query templates, temperature 0 and saved page snapshots, so repeated runs reuse the same sources
- **Coverage:** one targeted follow-up search for each unanswered question before marking it "Evidence insufficient"
- **n8n:** read real token usage from the model nodes, and format the research plan as readable text in the report
- **More scenarios:** fixed briefs from other industries in the scenario tests

The same design works for any market by changing the brief, and for related jobs such as competitor tracking or sales account research.

---

## Project structure

```text
marketmind/
├── mcp-server/                  # MCP server: research_query tool (SerpAPI)
│   └── server.py
├── n8n/
│   └── marketmind-workflow.json # importable n8n workflow
├── crewai_gtm/                  # CrewAI version (uv project)
│   ├── app.py                   # Streamlit chatbot
│   ├── src/crewai_gtm/
│   │   ├── config/agents.yaml   # the 4 agents
│   │   ├── config/tasks.yaml    # the 4 tasks
│   │   ├── flow.py              # CrewAI Flow: one step per agent + documenter
│   │   ├── models.py            # Pydantic models for plan and evidence
│   │   ├── tools/mcp_research_tool.py  # CrewAI to MCP bridge (max 8 searches)
│   │   ├── google_docs.py       # Google Docs + PDF export
│   │   └── utils.py             # logging, retries, metrics, report template
│   ├── tests/test_units.py
│   └── scripts/                 # scenario, link and consistency checks
└── docs/images/                 # screenshots and thumbnail
```

---

**Author:** Charan Reddy · License: [MIT](LICENSE)
