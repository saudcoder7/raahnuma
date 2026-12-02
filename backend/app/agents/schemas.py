"""Pydantic schemas for tools, orchestrator, checker, quiz, and study plans."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

AgentMode = Literal[
    "chat",
    "quiz",
    "summarise_chapter",
    "assignment_guide",
    "final_prep",
]

AgentStatus = Literal["ok", "limited", "unverified"]
ClaimStatus = Literal["supported", "unsupported", "uncited"]


class Citation(BaseModel):
    """A verified source reference pointing back to an ingested chunk and its pages."""

    chunk_id: str = Field(..., min_length=1)
    file_name: str = Field(..., min_length=1)
    pages: list[int] = Field(..., min_length=1)


class AgentStep(BaseModel):
    """Human-readable trace entry for the agent activity panel (never full document text)."""

    step_type: Literal["plan", "tool", "check", "repair", "limit", "answer"]
    tool_name: str | None = None
    description: str = Field(..., min_length=1)
    duration_ms: int = Field(default=0, ge=0)


class AgentAnswer(BaseModel):
    """Final verified response returned by the orchestrator + checker pipeline."""

    text: str
    citations: list[Citation] = Field(default_factory=list)
    steps: list[AgentStep] = Field(default_factory=list)
    status: AgentStatus = "ok"
    checked: bool = False


class CourseOverview(BaseModel):
    """Course summary returned by get_course_overview."""

    file_name: str
    page_count: int
    chapters: list[dict[str, object]]


class RetrievedChunkExcerpt(BaseModel):
    """A retrieved chunk excerpt with citation metadata and similarity score."""

    chunk_id: str
    file_name: str
    chapter_id: str
    chapter_title: str
    pages: list[int]
    score: float = 0.0
    text: str


class SearchNotesInput(BaseModel):
    query: str = Field(..., min_length=1)
    chapter_id: str | None = None
    k: int = Field(default=6, ge=1, le=20)


class SearchNotesOutput(BaseModel):
    query: str
    results: list[RetrievedChunkExcerpt] = Field(default_factory=list)


class ChapterTextInput(BaseModel):
    chapter_id: str = Field(..., min_length=1)


class ChapterTextOutput(BaseModel):
    chapter_id: str
    chapter_title: str
    file_name: str
    start_page: int
    end_page: int
    chunks: list[RetrievedChunkExcerpt] = Field(default_factory=list)


class QuizQuestion(BaseModel):
    """A single generated quiz question grounded in retrieved course chunks."""

    question_id: str = Field(..., min_length=1)
    chapter_id: str = Field(..., min_length=1)
    question_type: Literal["mcq", "short_answer"] = "mcq"
    question: str = Field(..., min_length=1)
    options: list[str] = Field(default_factory=list)
    correct_answer: str = Field(..., min_length=1)
    explanation: str = Field(..., min_length=1)
    file_name: str = Field(..., min_length=1)
    pages: list[int] = Field(..., min_length=1)


class GenerateQuizInput(BaseModel):
    chapter_ids: list[str] = Field(..., min_length=1)
    n: int = Field(default=5, ge=1, le=20)
    question_types: list[Literal["mcq", "short_answer"]] = Field(
        default_factory=lambda: ["mcq"]
    )


class GenerateQuizOutput(BaseModel):
    questions: list[QuizQuestion] = Field(default_factory=list)


class GradeAnswerInput(BaseModel):
    question_id: str = Field(..., min_length=1)
    answer: str = Field(..., min_length=1)


class GradeAnswerOutput(BaseModel):
    question_id: str
    chapter_id: str
    is_correct: bool
    correct_answer: str
    explanation: str
    file_name: str
    pages: list[int]


class QuizAttempt(BaseModel):
    question_id: str
    chapter_id: str
    user_answer: str
    is_correct: bool
    explanation: str
    pages: list[int]
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ChapterWeakSpot(BaseModel):
    chapter_id: str
    chapter_title: str
    start_page: int
    end_page: int
    attempts: int
    correct: int
    accuracy: float
    is_weak: bool


class WeakSpotsOutput(BaseModel):
    chapters: list[ChapterWeakSpot] = Field(default_factory=list)


class StudyPlanDay(BaseModel):
    day: int = Field(..., ge=1)
    date: str = ""
    topics: list[str] = Field(default_factory=list)
    hours: float = Field(..., gt=0)
    priority: Literal["high", "medium", "low"] = "medium"
    tasks: list[str] = Field(default_factory=list)


class StudyPlan(BaseModel):
    exam_date: str = Field(..., min_length=1)
    days: list[StudyPlanDay] = Field(..., min_length=1)
    must_remember: list[str] = Field(default_factory=list)
    last_15_minutes: list[str] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class SaveStudyPlanInput(BaseModel):
    exam_date: str = Field(..., min_length=1)
    days: list[StudyPlanDay] = Field(..., min_length=1)
    must_remember: list[str] = Field(default_factory=list)
    last_15_minutes: list[str] = Field(default_factory=list)


class SaveStudyPlanOutput(BaseModel):
    saved: bool
    exam_date: str
    day_count: int
    plan: StudyPlan


class ClaimCheck(BaseModel):
    """Structured verdict on an individual factual claim in a draft answer."""

    claim: str = Field(..., min_length=1)
    status: ClaimStatus
    cited_pages: list[int] = Field(default_factory=list)
    reason: str = ""


class CheckerReport(BaseModel):
    """Structured JSON output from the citation-checker Gemini call."""

    claims: list[ClaimCheck] = Field(default_factory=list)
