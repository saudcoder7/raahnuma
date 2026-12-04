"""FastAPI routes for Raahnuma courses, chat, quizzes, study plans, saved answers, and search."""

from __future__ import annotations

import gc
import logging
import threading
import uuid
from pathlib import Path
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from firebase_admin import firestore as fb_firestore

from app.agents.llm import AgentConfigurationError, AgentError, AgentModelError
from app.agents.orchestrator import AgentOrchestrator
from app.api_schemas import (
    ChatDetailResponse,
    ChatRequest,
    ChatResponse,
    ChatSummary,
    ChatUpdateRequest,
    CourseSummaryResponse,
    CreateQuizRequest,
    CreateQuizResponse,
    PlanRequest,
    PlanResponse,
    PublicQuizQuestion,
    QuizAnswerRequest,
    QuizAnswerResponse,
    ReadinessResponse,
    SaveAnswerRequest,
    SavedAnswerResponse,
    SearchHit,
    SearchResponse,
)
from app.auth import AuthenticatedUser, get_current_user, get_firebase_app
from app.config import Settings, get_settings
from app.ingest import IngestError, ingest_pdf
from app.rate_limit import RateLimiter
from app.storage import AppRepository, FirestoreRepository
from app.tools import CourseToolbox, ToolExecutionError

logger = logging.getLogger(__name__)
router = APIRouter()

_UPLOAD_READ_CHUNK_BYTES = 256 * 1024
_GLOBAL_INGEST_SEMAPHORE = threading.BoundedSemaphore(2)


def get_repository(request: Request, settings: Settings = Depends(get_settings)) -> AppRepository:
    """Return configured repository from app.state, lazily initializing FirestoreRepository."""
    repo = getattr(request.app.state, "repository", None)
    if repo is not None:
        return repo
    app = get_firebase_app(settings)
    db = fb_firestore.client(app=app)
    repo = FirestoreRepository(db, chunk_cache_ttl_seconds=settings.chunk_cache_ttl_seconds)
    request.app.state.repository = repo
    return repo


def get_rate_limiter(request: Request) -> RateLimiter:
    """Return shared RateLimiter instance from app.state."""
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        limiter = RateLimiter(window_seconds=60)
        request.app.state.rate_limiter = limiter
    return limiter


def get_genai_client_override(request: Request) -> Any | None:
    """Return optional mocked/shared GenAI client stored on app.state."""
    return getattr(request.app.state, "genai_client", None)


def _enforce_rate_limit(
    *,
    limiter: RateLimiter,
    uid: str,
    bucket: str,
    limit: int,
) -> None:
    allowed, retry_after = limiter.check(uid=uid, bucket=bucket, limit=limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


def _enforce_daily_cap(
    *,
    repo: AppRepository,
    uid: str,
    daily_cap: int,
) -> None:
    allowed, retry_after = repo.consume_model_call(uid, daily_cap)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily AI usage limit reached. Please try again tomorrow.",
            headers={"Retry-After": str(retry_after)},
        )


def _require_course_ready(
    repo: AppRepository,
    uid: str,
    course_id: str,
) -> dict[str, Any]:
    course = repo.get_course(uid, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if course.get("status") != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Course document is not ready yet.",
        )
    return course


def _run_background_ingest(
    *,
    repo: AppRepository,
    uid: str,
    course_id: str,
    pdf_bytes: bytes,
    file_name: str,
    settings: Settings,
    genai_client: Any | None,
) -> None:
    """Process PDF in memory and save only extracted chapters and chunks (never raw PDF)."""
    with _GLOBAL_INGEST_SEMAPHORE:
        try:
            _, result = ingest_pdf(
                pdf_bytes=pdf_bytes,
                file_name=file_name,
                genai_client=genai_client,
                gemini_model=settings.gemini_model or None,
                embedding_model=settings.gemini_embedding_model or None,
                embedding_dim=settings.gemini_embedding_dim or None,
                max_upload_mb=settings.max_upload_mb,
                max_pdf_pages=settings.max_pdf_pages,
                timeout_seconds=settings.processing_timeout_seconds,
            )
            repo.complete_course_ingest(uid=uid, course_id=course_id, result=result)
        except IngestError as exc:
            repo.fail_course_ingest(uid=uid, course_id=course_id, error_message=str(exc))
        except Exception:
            logger.warning("Background ingestion failed unexpectedly for course_id=%s", course_id)
            repo.fail_course_ingest(
                uid=uid,
                course_id=course_id,
                error_message="Failed to process PDF file.",
            )
        finally:
            del pdf_bytes
            gc.collect()


@router.post("/courses", response_model=CourseSummaryResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_course(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
    genai_client: Any | None = Depends(get_genai_client_override),
) -> CourseSummaryResponse:
    """Upload a PDF course file with streaming size check and background ingestion."""
    _enforce_rate_limit(
        limiter=limiter,
        uid=user.uid,
        bucket="upload",
        limit=settings.strict_rate_limit_per_minute,
    )

    if repo.count_courses(user.uid) >= settings.max_courses_per_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum of {settings.max_courses_per_user} courses reached.",
        )

    if repo.count_active_ingests(user.uid) >= settings.max_concurrent_ingests_per_user:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many concurrent file uploads in progress. Please wait.",
            headers={"Retry-After": "10"},
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    chunks: list[bytes] = []
    total_bytes = 0
    header_checked = False
    while True:
        chunk = await file.read(_UPLOAD_READ_CHUNK_BYTES)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            await file.close()
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Uploaded file exceeds {settings.max_upload_mb} MB limit.",
            )
        chunks.append(chunk)
        if not header_checked:
            prefix = b"".join(chunks)[:1024].lstrip()
            if len(prefix) >= 4:
                header_checked = True
                if not prefix.startswith(b"%PDF"):
                    await file.close()
                    raise HTTPException(
                        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                        detail="Unsupported file type. Only valid PDF files are accepted.",
                    )
    await file.close()

    pdf_bytes = b"".join(chunks)
    if not pdf_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file is empty.",
        )

    if not header_checked and not pdf_bytes[:1024].lstrip().startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file type. Only valid PDF files are accepted.",
        )

    _enforce_daily_cap(repo=repo, uid=user.uid, daily_cap=settings.daily_model_call_cap)

    raw_name = Path(file.filename or "course.pdf").name
    course_title = (title or Path(raw_name).stem or "Course").strip()[:120]
    course_id = f"course-{uuid.uuid4().hex[:10]}"

    course_doc = repo.create_course(
        uid=user.uid,
        course_id=course_id,
        title=course_title,
        file_name=raw_name,
        ttl_days=settings.course_ttl_days,
    )

    background_tasks.add_task(
        _run_background_ingest,
        repo=repo,
        uid=user.uid,
        course_id=course_id,
        pdf_bytes=pdf_bytes,
        file_name=raw_name,
        settings=settings,
        genai_client=genai_client,
    )

    return CourseSummaryResponse.model_validate(course_doc)


@router.get("/courses", response_model=list[CourseSummaryResponse])
def list_courses(
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> list[CourseSummaryResponse]:
    """List all courses belonging to the authenticated user."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="read", limit=settings.rate_limit_per_minute
    )
    return [CourseSummaryResponse.model_validate(c) for c in repo.list_courses(user.uid)]


@router.get("/courses/{course_id}", response_model=CourseSummaryResponse)
def get_course(
    course_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> CourseSummaryResponse:
    """Return a single course and its ingestion status (404 if not owned by user)."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="read", limit=settings.rate_limit_per_minute
    )
    course = repo.get_course(user.uid, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    return CourseSummaryResponse.model_validate(course)


@router.delete("/courses/{course_id}", status_code=status.HTTP_200_OK)
def delete_course(
    course_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> dict[str, Any]:
    """Delete a course and all its subcollections."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="write", limit=settings.rate_limit_per_minute
    )
    deleted = repo.delete_course(user.uid, course_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    return {"deleted": True, "id": course_id}


@router.post("/courses/{course_id}/chat", response_model=ChatResponse)
def chat_with_course(
    course_id: str,
    body: ChatRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
    genai_client: Any | None = Depends(get_genai_client_override),
) -> ChatResponse:
    """Run the orchestrator and citation checker on a course, saving chat history."""
    _enforce_rate_limit(
        limiter=limiter,
        uid=user.uid,
        bucket="chat",
        limit=settings.strict_rate_limit_per_minute,
    )
    if len(body.message) > settings.max_chat_message_length:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Message exceeds maximum length of {settings.max_chat_message_length} characters.",
        )

    _require_course_ready(repo, user.uid, course_id)
    store = repo.get_course_store(user.uid, course_id)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    _enforce_daily_cap(repo=repo, uid=user.uid, daily_cap=settings.daily_model_call_cap)

    chat_title = (body.message.strip() or f"{body.mode.replace('_', ' ').title()}")[:80]
    chat_doc = repo.create_or_get_chat(
        uid=user.uid,
        course_id=course_id,
        chat_id=body.chat_id,
        title=chat_title,
        mode=body.mode,
    )
    existing_chat = repo.get_chat(user.uid, chat_doc["id"])
    history = [
        {"role": m.get("role", "user"), "content": m.get("text", "")}
        for m in (existing_chat or {}).get("messages", [])[-6:]
    ]

    orchestrator = AgentOrchestrator(
        store,
        genai_client=genai_client,
        gemini_model=settings.gemini_model or None,
        embedding_model=settings.gemini_embedding_model or None,
        embedding_dim=settings.gemini_embedding_dim or None,
        max_rounds=settings.agent_max_rounds,
        time_budget_seconds=settings.agent_time_budget_seconds,
        max_output_tokens=settings.agent_max_output_tokens,
    )

    try:
        answer = orchestrator.run(
            mode=body.mode,
            query=body.message,
            chapter_id=body.chapter_ids[0] if body.chapter_ids and len(body.chapter_ids) == 1 else None,
            chapter_ids=body.chapter_ids,
            exam_date=body.exam_date,
            history=history,
        )
    except AgentConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except (AgentModelError, AgentError) as exc:
        logger.error("Chat agent failed for course_id=%s: %s: %s", course_id, type(exc).__name__, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The AI model is temporarily unavailable. Please try again.",
        ) from exc

    repo.append_chat_exchange(
        uid=user.uid,
        course_id=course_id,
        chat_id=chat_doc["id"],
        user_text=body.message or f"[{body.mode}]",
        answer=answer,
    )

    return ChatResponse(
        chat_id=chat_doc["id"],
        text=answer.text,
        citations=answer.citations,
        steps=answer.steps,
        status=answer.status,
        checked=answer.checked,
    )


@router.get("/courses/{course_id}/chats", response_model=list[ChatSummary])
def list_course_chats(
    course_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> list[ChatSummary]:
    """List chats for a course owned by the user."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="read", limit=settings.rate_limit_per_minute
    )
    if repo.get_course(user.uid, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    return [ChatSummary.model_validate(c) for c in repo.list_chats(user.uid, course_id)]


@router.get("/chats/{chat_id}", response_model=ChatDetailResponse)
def get_chat_detail(
    chat_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> ChatDetailResponse:
    """Return a chat and its messages (404 if not owned by user)."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="read", limit=settings.rate_limit_per_minute
    )
    chat = repo.get_chat(user.uid, chat_id)
    if chat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return ChatDetailResponse.model_validate(chat)


@router.patch("/chats/{chat_id}", response_model=ChatSummary)
def update_chat(
    chat_id: str,
    body: ChatUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> ChatSummary:
    """Rename or pin/unpin a chat."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="write", limit=settings.rate_limit_per_minute
    )
    updated = repo.update_chat(user.uid, chat_id, title=body.title, pinned=body.pinned)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return ChatSummary.model_validate(updated)


@router.delete("/chats/{chat_id}")
def delete_chat(
    chat_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> dict[str, Any]:
    """Delete a chat and all its messages."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="write", limit=settings.rate_limit_per_minute
    )
    if not repo.delete_chat(user.uid, chat_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return {"deleted": True, "id": chat_id}


@router.post("/courses/{course_id}/quiz", response_model=CreateQuizResponse)
def create_quiz(
    course_id: str,
    body: CreateQuizRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
    genai_client: Any | None = Depends(get_genai_client_override),
) -> CreateQuizResponse:
    """Generate a quiz session, keeping answers/explanations server-side only."""
    _enforce_rate_limit(
        limiter=limiter,
        uid=user.uid,
        bucket="quiz",
        limit=settings.strict_rate_limit_per_minute,
    )
    _require_course_ready(repo, user.uid, course_id)
    store = repo.get_course_store(user.uid, course_id)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    _enforce_daily_cap(repo=repo, uid=user.uid, daily_cap=settings.daily_model_call_cap)

    toolbox = CourseToolbox(
        store,
        genai_client=genai_client,
        gemini_model=settings.gemini_model or None,
        embedding_model=settings.gemini_embedding_model or None,
        embedding_dim=settings.gemini_embedding_dim or None,
    )
    try:
        quiz_output = toolbox.generate_quiz(
            chapter_ids=body.chapter_ids,
            n=body.n,
            question_types=body.question_types,
        )
    except ToolExecutionError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except (AgentConfigurationError, AgentModelError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not generate quiz right now. Please try again.",
        ) from exc

    quiz_id = f"quiz-{uuid.uuid4().hex[:10]}"
    repo.save_quiz_session(
        uid=user.uid,
        course_id=course_id,
        quiz_id=quiz_id,
        questions=quiz_output.questions,
    )

    public_questions = [
        PublicQuizQuestion(
            question_id=q.question_id,
            chapter_id=q.chapter_id,
            question_type=q.question_type,
            question=q.question,
            options=q.options,
            pages=q.pages,
        )
        for q in quiz_output.questions
    ]
    return CreateQuizResponse(
        quiz_id=quiz_id,
        course_id=course_id,
        questions=public_questions,
    )


@router.post("/quiz/{quiz_id}/answer", response_model=QuizAnswerResponse)
def answer_quiz_question(
    quiz_id: str,
    body: QuizAnswerRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
    genai_client: Any | None = Depends(get_genai_client_override),
) -> QuizAnswerResponse:
    """Grade one quiz answer, save the attempt, and return explanation and source pages."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="write", limit=settings.rate_limit_per_minute
    )
    course_id = repo.find_quiz_course(user.uid, quiz_id)
    if course_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")

    store = repo.get_course_store(user.uid, course_id)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    toolbox = CourseToolbox(
        store,
        genai_client=genai_client,
        gemini_model=settings.gemini_model or None,
        embedding_model=settings.gemini_embedding_model or None,
        embedding_dim=settings.gemini_embedding_dim or None,
    )
    try:
        graded = toolbox.grade_answer(question_id=body.question_id, answer=body.answer)
    except ToolExecutionError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return QuizAnswerResponse(
        quiz_id=quiz_id,
        question_id=graded.question_id,
        chapter_id=graded.chapter_id,
        is_correct=graded.is_correct,
        correct_answer=graded.correct_answer,
        explanation=graded.explanation,
        file_name=graded.file_name,
        pages=graded.pages,
    )


@router.get("/courses/{course_id}/readiness", response_model=ReadinessResponse)
def get_course_readiness(
    course_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> ReadinessResponse:
    """Return per-chapter quiz accuracy and recommend the weakest attempted chapter next."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="read", limit=settings.rate_limit_per_minute
    )
    if repo.get_course(user.uid, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    store = repo.get_course_store(user.uid, course_id)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    weak_spots = CourseToolbox(store).get_weak_spots()
    attempted = [ch for ch in weak_spots.chapters if ch.attempts > 0]
    study_next = min(attempted, key=lambda ch: (ch.accuracy, ch.start_page)) if attempted else None
    return ReadinessResponse(
        course_id=course_id,
        chapters=weak_spots.chapters,
        study_next=study_next,
    )


@router.post("/courses/{course_id}/plan", response_model=PlanResponse)
def generate_study_plan(
    course_id: str,
    body: PlanRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
    genai_client: Any | None = Depends(get_genai_client_override),
) -> PlanResponse:
    """Run final_prep mode for the given exam date and save the resulting study plan."""
    _enforce_rate_limit(
        limiter=limiter,
        uid=user.uid,
        bucket="plan",
        limit=settings.strict_rate_limit_per_minute,
    )
    _require_course_ready(repo, user.uid, course_id)
    store = repo.get_course_store(user.uid, course_id)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    _enforce_daily_cap(repo=repo, uid=user.uid, daily_cap=settings.daily_model_call_cap)

    orchestrator = AgentOrchestrator(
        store,
        genai_client=genai_client,
        gemini_model=settings.gemini_model or None,
        embedding_model=settings.gemini_embedding_model or None,
        embedding_dim=settings.gemini_embedding_dim or None,
        max_rounds=settings.agent_max_rounds,
        time_budget_seconds=settings.agent_time_budget_seconds,
        max_output_tokens=settings.agent_max_output_tokens,
    )
    try:
        answer = orchestrator.run(mode="final_prep", exam_date=body.exam_date)
    except AgentConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except (AgentModelError, AgentError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not build study plan right now. Please try again.",
        ) from exc

    return PlanResponse(
        course_id=course_id,
        plan=store.get_study_plan(),
        answer=answer,
    )


@router.get("/courses/{course_id}/plan", response_model=PlanResponse)
def get_latest_plan(
    course_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> PlanResponse:
    """Return the latest saved study plan for a course."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="read", limit=settings.rate_limit_per_minute
    )
    if repo.get_course(user.uid, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    store = repo.get_course_store(user.uid, course_id)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    return PlanResponse(course_id=course_id, plan=store.get_study_plan(), answer=None)


@router.post("/courses/{course_id}/saved", response_model=SavedAnswerResponse)
def save_course_answer(
    course_id: str,
    body: SaveAnswerRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> SavedAnswerResponse:
    """Bookmark/save an assistant answer for a course."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="write", limit=settings.rate_limit_per_minute
    )
    if repo.get_course(user.uid, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    saved = repo.save_answer(
        uid=user.uid,
        course_id=course_id,
        title=body.title,
        text=body.text,
        citations=body.citations,
    )
    return SavedAnswerResponse.model_validate(saved)


@router.get("/courses/{course_id}/saved", response_model=list[SavedAnswerResponse])
def list_saved_answers(
    course_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> list[SavedAnswerResponse]:
    """List saved answers for a course."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="read", limit=settings.rate_limit_per_minute
    )
    if repo.get_course(user.uid, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    return [SavedAnswerResponse.model_validate(item) for item in repo.list_saved_answers(user.uid, course_id)]


@router.get("/search", response_model=SearchResponse)
def search_user_workspace(
    q: str = Query(default="", max_length=200),
    course_id: str | None = Query(default=None),
    type: str | None = Query(default=None, alias="type"),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    repo: AppRepository = Depends(get_repository),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> SearchResponse:
    """Search across the authenticated user's chats, chapters, and saved answers (English & Urdu)."""
    _enforce_rate_limit(
        limiter=limiter, uid=user.uid, bucket="read", limit=settings.rate_limit_per_minute
    )
    hits = repo.search(
        uid=user.uid,
        query=q,
        course_id=course_id,
        item_type=type,
    )
    return SearchResponse(
        query=q,
        results=[SearchHit.model_validate(h) for h in hits],
    )
