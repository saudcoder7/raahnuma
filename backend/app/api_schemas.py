"""Pydantic request and response schemas for Raahnuma FastAPI routes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.agents.schemas import (
    AgentAnswer,
    AgentMode,
    AgentStep,
    ChapterWeakSpot,
    Citation,
    StudyPlan,
)


class CourseSummaryResponse(BaseModel):
    id: str
    title: str
    fileName: str
    status: Literal["processing", "ready", "failed"]
    errorMessage: str | None = None
    chapters: list[dict[str, Any]] = Field(default_factory=list)
    pageCount: int = 0
    chunkCount: int = 0
    warnings: list[str] = Field(default_factory=list)
    createdAt: str
    expiresAt: datetime | str | None = None


class ChatRequest(BaseModel):
    mode: AgentMode = "chat"
    message: str = Field(default="", max_length=10000)
    chapter_ids: list[str] | None = None
    chat_id: str | None = None
    exam_date: str | None = None


class ChatResponse(BaseModel):
    chat_id: str
    text: str
    citations: list[Citation] = Field(default_factory=list)
    steps: list[AgentStep] = Field(default_factory=list)
    status: Literal["ok", "limited", "unverified"]
    checked: bool


class ChatSummary(BaseModel):
    id: str
    courseId: str
    title: str
    pinned: bool = False
    mode: str = "chat"
    createdAt: str
    updatedAt: str


class ChatDetailResponse(ChatSummary):
    messages: list[dict[str, Any]] = Field(default_factory=list)


class ChatUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    pinned: bool | None = None


class CreateQuizRequest(BaseModel):
    chapter_ids: list[str] = Field(..., min_length=1)
    n: int = Field(default=5, ge=1, le=20)
    question_types: list[Literal["mcq", "short_answer"]] = Field(
        default_factory=lambda: ["mcq"]
    )


class PublicQuizQuestion(BaseModel):
    """Quiz question sent to the client without answer keys or explanations."""

    question_id: str
    chapter_id: str
    question_type: Literal["mcq", "short_answer"]
    question: str
    options: list[str] = Field(default_factory=list)
    pages: list[int] = Field(default_factory=list)


class CreateQuizResponse(BaseModel):
    quiz_id: str
    course_id: str
    questions: list[PublicQuizQuestion] = Field(default_factory=list)


class QuizAnswerRequest(BaseModel):
    question_id: str = Field(..., min_length=1)
    answer: str = Field(..., min_length=1, max_length=2000)


class QuizAnswerResponse(BaseModel):
    quiz_id: str
    question_id: str
    chapter_id: str
    is_correct: bool
    correct_answer: str
    explanation: str
    file_name: str
    pages: list[int]


class ReadinessResponse(BaseModel):
    course_id: str
    chapters: list[ChapterWeakSpot] = Field(default_factory=list)
    study_next: ChapterWeakSpot | None = None


class PlanRequest(BaseModel):
    exam_date: str = Field(..., min_length=1, max_length=40)


class PlanResponse(BaseModel):
    course_id: str
    plan: StudyPlan | None = None
    answer: AgentAnswer | None = None


class SaveAnswerRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    text: str = Field(..., min_length=1, max_length=12000)
    citations: list[Citation] = Field(default_factory=list)


class SavedAnswerResponse(BaseModel):
    id: str
    courseId: str
    title: str
    text: str
    citations: list[Citation] = Field(default_factory=list)
    createdAt: str


class SearchHit(BaseModel):
    type: Literal["chat", "chapter", "saved"]
    title: str
    snippet: str
    target: str
    course_id: str
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchHit] = Field(default_factory=list)
