"""
STRUCTURED OUTPUTS
------------------
Pydantic models force the Head Planner and the Research Agent to return
clean JSON in a fixed shape (no free text). This is what makes the
hand-off between agents reliable and testable.
"""

from pydantic import BaseModel, Field


class PlanTask(BaseModel):
    task_id: str = Field(description="T001, T002, T003 or T004")
    agent: str = Field(description="'Research Agent' or 'Analyst Agent'")
    objective: str
    competitors: list[str] = []
    questions: list[str] = []
    expected_output: str = ""
    dependencies: list[str] = []


class ResearchPlan(BaseModel):
    objective: str
    competitors: list[str] = []
    tasks: list[PlanTask]


class Evidence(BaseModel):
    evidence_id: str = Field(description="E001, E002 ...")
    task_id: str
    question: str
    finding: str
    snippet: str = ""
    source_title: str = ""
    url: str = ""
    accessed_at: str = ""
    source_type: str = Field(default="secondary", description="primary | top-tier | secondary")


class EvidenceSet(BaseModel):
    evidence: list[Evidence]
    unanswered_questions: list[str] = []
