"""Storage protocol and in-memory implementation for courses, chunks, quizzes, and plans."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.agents.schemas import QuizAttempt, QuizQuestion, StudyPlan
from app.models import Chapter, Chunk, IngestResult


@runtime_checkable
class CourseStore(Protocol):
    """Storage abstraction separating tools and agents from Firestore persistence."""

    @property
    def file_name(self) -> str:
        """Primary course file name."""
        ...

    @property
    def page_count(self) -> int:
        """Total number of pages in the course document."""
        ...

    def get_chapters(self) -> list[Chapter]:
        """Return all chapters ordered by start_page."""
        ...

    def get_chunks(self, chapter_id: str | None = None) -> list[Chunk]:
        """Return all chunks, or chunks scoped to chapter_id."""
        ...

    def save_quiz_questions(self, questions: list[QuizQuestion]) -> None:
        """Persist generated quiz questions so grade_answer can look them up."""
        ...

    def get_quiz_question(self, question_id: str) -> QuizQuestion | None:
        """Look up a previously generated quiz question by ID."""
        ...

    def save_quiz_attempt(self, attempt: QuizAttempt) -> None:
        """Record a student's graded quiz attempt."""
        ...

    def list_quiz_attempts(self) -> list[QuizAttempt]:
        """Return all recorded quiz attempts for this course."""
        ...

    def save_study_plan(self, plan: StudyPlan) -> None:
        """Save the latest final-exam study plan."""
        ...

    def get_study_plan(self) -> StudyPlan | None:
        """Return the saved study plan, if any."""
        ...


class InMemoryCourseStore:
    """In-memory CourseStore for local development, CLI, and unit tests."""

    def __init__(
        self,
        *,
        file_name: str,
        page_count: int,
        chapters: list[Chapter],
        chunks: list[Chunk],
    ) -> None:
        self._file_name = file_name
        self._page_count = page_count
        self._chapters = sorted(chapters, key=lambda ch: ch.start_page)
        self._chunks = sorted(chunks, key=lambda ck: ck.chunk_index)
        self._questions: dict[str, QuizQuestion] = {}
        self._attempts: list[QuizAttempt] = []
        self._study_plan: StudyPlan | None = None

    @classmethod
    def from_ingest_result(cls, result: IngestResult) -> InMemoryCourseStore:
        """Construct an InMemoryCourseStore from a Phase 2 IngestResult."""
        return cls(
            file_name=result.file_name,
            page_count=result.page_count,
            chapters=list(result.chapters),
            chunks=list(result.chunks),
        )

    @property
    def file_name(self) -> str:
        return self._file_name

    @property
    def page_count(self) -> int:
        return self._page_count

    def get_chapters(self) -> list[Chapter]:
        return list(self._chapters)

    def get_chunks(self, chapter_id: str | None = None) -> list[Chunk]:
        if chapter_id is None:
            return list(self._chunks)
        return [ck for ck in self._chunks if ck.chapter_id == chapter_id]

    def save_quiz_questions(self, questions: list[QuizQuestion]) -> None:
        for question in questions:
            self._questions[question.question_id] = question

    def get_quiz_question(self, question_id: str) -> QuizQuestion | None:
        return self._questions.get(question_id)

    def save_quiz_attempt(self, attempt: QuizAttempt) -> None:
        self._attempts.append(attempt)

    def list_quiz_attempts(self) -> list[QuizAttempt]:
        return list(self._attempts)

    def save_study_plan(self, plan: StudyPlan) -> None:
        self._study_plan = plan

    def get_study_plan(self) -> StudyPlan | None:
        return self._study_plan
