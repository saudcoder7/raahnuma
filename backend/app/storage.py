"""Firestore and in-memory persistence for Raahnuma courses, chunks, chats, quizzes, plans, and usage."""

from __future__ import annotations

import re
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol, runtime_checkable

from firebase_admin import firestore as fb_firestore

from app.agents.schemas import (
    AgentAnswer,
    Citation,
    QuizAttempt,
    QuizQuestion,
    StudyPlan,
)
from app.models import Chapter, Chunk, IngestResult
from app.store import CourseStore, InMemoryCourseStore

FIRESTORE_BATCH_LIMIT = 500


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def normalize_search_text(text: str) -> str:
    """Normalize English and Urdu text to NFC + casefold for substring search."""
    normalized = unicodedata.normalize("NFC", text).casefold()
    return re.sub(r"\s+", " ", normalized).strip()


def _seconds_until_utc_midnight() -> int:
    now = datetime.now(timezone.utc)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((tomorrow - now).total_seconds()))


def _score_text_match(query_norm: str, haystack_norm: str) -> float:
    """Score query relevance against normalized text (supports Urdu and English)."""
    if not query_norm or not haystack_norm:
        return 0.0
    if query_norm in haystack_norm:
        return 1.0 + (len(query_norm) / max(len(haystack_norm), 1))
    tokens = [tok for tok in query_norm.split() if tok]
    if not tokens:
        return 0.0
    hits = sum(1 for tok in tokens if tok in haystack_norm)
    if hits == 0:
        return 0.0
    return (hits / len(tokens)) * 0.8


def _make_snippet(text: str, query: str, max_len: int = 160) -> str:
    """Extract a short snippet around the matched query or start of text."""
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= max_len:
        return clean
    idx = clean.casefold().find(query.strip().casefold())
    if idx < 0:
        return clean[:max_len].rstrip() + "..."
    start = max(0, idx - 40)
    end = min(len(clean), start + max_len)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    return f"{prefix}{clean[start:end].strip()}{suffix}"


class ChunkCache:
    """Bounded, short-TTL thread-safe in-memory cache of course chunks keyed by (uid, course_id)."""

    def __init__(self, ttl_seconds: int = 300, max_courses: int = 5) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_courses = max(1, max_courses)
        self._lock = threading.Lock()
        self._entries: dict[tuple[str, str], tuple[float, list[Chunk]]] = {}

    def get(self, uid: str, course_id: str) -> list[Chunk] | None:
        key = (uid, course_id)
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            expires_at, chunks = entry
            if now >= expires_at:
                self._entries.pop(key, None)
                return None
            return list(chunks)

    def set(self, uid: str, course_id: str, chunks: list[Chunk]) -> None:
        key = (uid, course_id)
        expires_at = time.monotonic() + self.ttl_seconds
        with self._lock:
            if key not in self._entries and len(self._entries) >= self.max_courses:
                oldest_key = min(self._entries.items(), key=lambda item: item[1][0])[0]
                self._entries.pop(oldest_key, None)
            self._entries[key] = (expires_at, list(chunks))

    def invalidate(self, uid: str, course_id: str) -> None:
        with self._lock:
            self._entries.pop((uid, course_id), None)


class FirestoreCourseStore:
    """CourseStore implementation backed by Cloud Firestore under users/{uid}/courses/{courseId}."""

    def __init__(
        self,
        *,
        db: Any,
        uid: str,
        course_id: str,
        course_doc: dict[str, Any],
        chunk_cache: ChunkCache,
    ) -> None:
        self._db = db
        self._uid = uid
        self._course_id = course_id
        self._course_doc = course_doc
        self._chunk_cache = chunk_cache
        self._course_ref = (
            db.collection("users")
            .document(uid)
            .collection("courses")
            .document(course_id)
        )

    @property
    def file_name(self) -> str:
        return str(self._course_doc.get("fileName") or self._course_doc.get("title") or "course.pdf")

    @property
    def page_count(self) -> int:
        return int(self._course_doc.get("pageCount") or 0)

    def get_chapters(self) -> list[Chapter]:
        raw = self._course_doc.get("chapters") or []
        chapters = [Chapter.model_validate(item) for item in raw]
        return sorted(chapters, key=lambda ch: ch.start_page)

    def get_chunks(self, chapter_id: str | None = None) -> list[Chunk]:
        cached = self._chunk_cache.get(self._uid, self._course_id)
        if cached is None:
            docs = self._course_ref.collection("chunks").stream()
            loaded: list[Chunk] = []
            for doc in docs:
                data = doc.to_dict() or {}
                loaded.append(
                    Chunk(
                        id=str(data.get("id") or doc.id),
                        chapter_id=str(data["chapterId"]),
                        chapter_title=str(data.get("chapterTitle", "")),
                        file_name=str(data.get("fileName") or self.file_name),
                        pages=[int(p) for p in data.get("pages", [])],
                        chunk_index=int(data.get("chunkIndex", 0)),
                        text=str(data.get("text", "")),
                        embedding=[float(x) for x in data.get("embedding", [])],
                    )
                )
            loaded.sort(key=lambda ck: ck.chunk_index)
            self._chunk_cache.set(self._uid, self._course_id, loaded)
            cached = loaded

        if chapter_id is None:
            return list(cached)
        return [ck for ck in cached if ck.chapter_id == chapter_id]

    def save_chunks_batched(self, chunks: list[Chunk]) -> None:
        """Persist chunks in Firestore batches of at most 500 writes."""
        chunks_col = self._course_ref.collection("chunks")
        for start in range(0, len(chunks), FIRESTORE_BATCH_LIMIT):
            batch = self._db.batch()
            for chunk in chunks[start : start + FIRESTORE_BATCH_LIMIT]:
                doc_ref = chunks_col.document(chunk.id)
                batch.set(
                    doc_ref,
                    {
                        "id": chunk.id,
                        "chapterId": chunk.chapter_id,
                        "chapterTitle": chunk.chapter_title,
                        "fileName": chunk.file_name,
                        "pages": chunk.pages,
                        "chunkIndex": chunk.chunk_index,
                        "text": chunk.text,
                        "embedding": chunk.embedding,
                    },
                )
            batch.commit()
        self._chunk_cache.set(self._uid, self._course_id, chunks)

    def save_quiz_questions(
        self,
        questions: list[QuizQuestion],
        quiz_id: str | None = None,
    ) -> None:
        resolved_quiz_id = quiz_id or f"quiz-{uuid.uuid4().hex[:10]}"
        quiz_ref = self._course_ref.collection("quizzes").document(resolved_quiz_id)
        quiz_ref.set(
            {
                "id": resolved_quiz_id,
                "courseId": self._course_id,
                "createdAt": utc_now_iso(),
                "questions": [q.model_dump() for q in questions],
            }
        )

    def get_quiz_question(self, question_id: str) -> QuizQuestion | None:
        for quiz_doc in self._course_ref.collection("quizzes").stream():
            data = quiz_doc.to_dict() or {}
            for raw_q in data.get("questions", []):
                if raw_q.get("question_id") == question_id:
                    return QuizQuestion.model_validate(raw_q)
        return None

    def save_quiz_attempt(self, attempt: QuizAttempt) -> None:
        attempt_id = f"att-{uuid.uuid4().hex[:10]}"
        self._course_ref.collection("quizAttempts").document(attempt_id).set(
            attempt.model_dump()
        )

    def list_quiz_attempts(self) -> list[QuizAttempt]:
        docs = self._course_ref.collection("quizAttempts").stream()
        return [QuizAttempt.model_validate(doc.to_dict() or {}) for doc in docs]

    def save_study_plan(self, plan: StudyPlan) -> None:
        self._course_ref.collection("plans").document("latest").set(plan.model_dump())

    def get_study_plan(self) -> StudyPlan | None:
        snap = self._course_ref.collection("plans").document("latest").get()
        if not snap.exists:
            return None
        return StudyPlan.model_validate(snap.to_dict() or {})


@runtime_checkable
class AppRepository(Protocol):
    """User-scoped persistence interface for all Raahnuma FastAPI routes."""

    def count_courses(self, uid: str) -> int: ...

    def count_active_ingests(self, uid: str) -> int: ...

    def create_course(
        self,
        *,
        uid: str,
        course_id: str,
        title: str,
        file_name: str,
        ttl_days: int | None = None,
    ) -> dict[str, Any]: ...

    def complete_course_ingest(
        self,
        *,
        uid: str,
        course_id: str,
        result: IngestResult,
    ) -> None: ...

    def fail_course_ingest(self, *, uid: str, course_id: str, error_message: str) -> None: ...

    def list_courses(self, uid: str) -> list[dict[str, Any]]: ...

    def get_course(self, uid: str, course_id: str) -> dict[str, Any] | None: ...

    def delete_course(self, uid: str, course_id: str) -> bool: ...

    def get_course_store(self, uid: str, course_id: str) -> CourseStore | None: ...

    def create_or_get_chat(
        self,
        *,
        uid: str,
        course_id: str,
        chat_id: str | None,
        title: str,
        mode: str,
    ) -> dict[str, Any]: ...

    def append_chat_exchange(
        self,
        *,
        uid: str,
        course_id: str,
        chat_id: str,
        user_text: str,
        answer: AgentAnswer,
    ) -> None: ...

    def list_chats(self, uid: str, course_id: str) -> list[dict[str, Any]]: ...

    def get_chat(self, uid: str, chat_id: str) -> dict[str, Any] | None: ...

    def update_chat(
        self,
        uid: str,
        chat_id: str,
        *,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> dict[str, Any] | None: ...

    def delete_chat(self, uid: str, chat_id: str) -> bool: ...

    def save_quiz_session(
        self,
        *,
        uid: str,
        course_id: str,
        quiz_id: str,
        questions: list[QuizQuestion],
    ) -> None: ...

    def find_quiz_course(self, uid: str, quiz_id: str) -> str | None: ...

    def save_answer(
        self,
        *,
        uid: str,
        course_id: str,
        title: str,
        text: str,
        citations: list[Citation],
    ) -> dict[str, Any]: ...

    def list_saved_answers(self, uid: str, course_id: str) -> list[dict[str, Any]]: ...

    def search(
        self,
        *,
        uid: str,
        query: str,
        course_id: str | None = None,
        item_type: str | None = None,
        scan_limit: int = 50,
    ) -> list[dict[str, Any]]: ...

    def consume_model_call(self, uid: str, daily_cap: int) -> tuple[bool, int]: ...


class InMemoryRepository:
    """Thread-safe in-memory AppRepository for unit tests without Firestore emulator."""

    def __init__(self, chunk_cache_ttl_seconds: int = 300) -> None:
        self._lock = threading.Lock()
        self._courses: dict[str, dict[str, dict[str, Any]]] = {}
        self._stores: dict[tuple[str, str], InMemoryCourseStore] = {}
        self._chats: dict[str, dict[str, dict[str, Any]]] = {}
        self._chat_messages: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._quiz_index: dict[tuple[str, str], str] = {}
        self._saved_answers: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._daily_usage: dict[tuple[str, str], int] = {}
        self._chunk_cache = ChunkCache(ttl_seconds=chunk_cache_ttl_seconds)

    def count_courses(self, uid: str) -> int:
        with self._lock:
            return len(self._courses.get(uid, {}))

    def count_active_ingests(self, uid: str) -> int:
        with self._lock:
            return sum(
                1
                for c in self._courses.get(uid, {}).values()
                if c.get("status") == "processing"
            )

    def create_course(
        self,
        *,
        uid: str,
        course_id: str,
        title: str,
        file_name: str,
        ttl_days: int | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=ttl_days)).isoformat() if ttl_days else None
        doc = {
            "id": course_id,
            "title": title,
            "fileName": file_name,
            "status": "processing",
            "errorMessage": None,
            "chapters": [],
            "pageCount": 0,
            "chunkCount": 0,
            "warnings": [],
            "createdAt": now.isoformat(),
            "expiresAt": expires_at,
        }
        with self._lock:
            self._courses.setdefault(uid, {})[course_id] = doc
            self._stores[(uid, course_id)] = InMemoryCourseStore(
                file_name=file_name,
                page_count=0,
                chapters=[],
                chunks=[],
            )
        return dict(doc)

    def complete_course_ingest(
        self,
        *,
        uid: str,
        course_id: str,
        result: IngestResult,
    ) -> None:
        with self._lock:
            course = self._courses.get(uid, {}).get(course_id)
            if course is None:
                return
            course["status"] = "ready"
            course["errorMessage"] = None
            course["chapters"] = [ch.model_dump() for ch in result.chapters]
            course["pageCount"] = result.page_count
            course["chunkCount"] = len(result.chunks)
            course["warnings"] = list(result.warnings)
            self._stores[(uid, course_id)] = InMemoryCourseStore.from_ingest_result(result)

    def fail_course_ingest(self, *, uid: str, course_id: str, error_message: str) -> None:
        with self._lock:
            course = self._courses.get(uid, {}).get(course_id)
            if course is not None:
                course["status"] = "failed"
                course["errorMessage"] = error_message

    def list_courses(self, uid: str) -> list[dict[str, Any]]:
        with self._lock:
            courses = [dict(c) for c in self._courses.get(uid, {}).values()]
        courses.sort(key=lambda c: c.get("createdAt", ""), reverse=True)
        return courses

    def get_course(self, uid: str, course_id: str) -> dict[str, Any] | None:
        with self._lock:
            course = self._courses.get(uid, {}).get(course_id)
            return dict(course) if course is not None else None

    def delete_course(self, uid: str, course_id: str) -> bool:
        with self._lock:
            user_courses = self._courses.get(uid, {})
            if course_id not in user_courses:
                return False
            del user_courses[course_id]
            self._stores.pop((uid, course_id), None)
            self._saved_answers.pop((uid, course_id), None)
            user_chats = self._chats.get(uid, {})
            for cid in [k for k, v in user_chats.items() if v.get("courseId") == course_id]:
                del user_chats[cid]
                self._chat_messages.pop((uid, cid), None)
            for qk in [k for k, v in self._quiz_index.items() if k[0] == uid and v == course_id]:
                del self._quiz_index[qk]
            self._chunk_cache.invalidate(uid, course_id)
            return True

    def get_course_store(self, uid: str, course_id: str) -> CourseStore | None:
        with self._lock:
            return self._stores.get((uid, course_id))

    def create_or_get_chat(
        self,
        *,
        uid: str,
        course_id: str,
        chat_id: str | None,
        title: str,
        mode: str,
    ) -> dict[str, Any]:
        with self._lock:
            user_chats = self._chats.setdefault(uid, {})
            if chat_id and chat_id in user_chats and user_chats[chat_id].get("courseId") == course_id:
                return dict(user_chats[chat_id])
            new_id = chat_id or f"chat-{uuid.uuid4().hex[:10]}"
            now = utc_now_iso()
            chat_doc = {
                "id": new_id,
                "courseId": course_id,
                "title": title[:100] or "New Chat",
                "pinned": False,
                "mode": mode,
                "createdAt": now,
                "updatedAt": now,
                "search_text": normalize_search_text(title),
            }
            user_chats[new_id] = chat_doc
            self._chat_messages[(uid, new_id)] = []
            return dict(chat_doc)

    def append_chat_exchange(
        self,
        *,
        uid: str,
        course_id: str,
        chat_id: str,
        user_text: str,
        answer: AgentAnswer,
    ) -> None:
        now = utc_now_iso()
        with self._lock:
            chat_doc = self._chats.get(uid, {}).get(chat_id)
            if chat_doc is None:
                return
            msgs = self._chat_messages.setdefault((uid, chat_id), [])
            msgs.append(
                {
                    "id": f"msg-{uuid.uuid4().hex[:8]}",
                    "role": "user",
                    "text": user_text,
                    "citations": [],
                    "agentSteps": [],
                    "status": "ok",
                    "createdAt": now,
                }
            )
            msgs.append(
                {
                    "id": f"msg-{uuid.uuid4().hex[:8]}",
                    "role": "assistant",
                    "text": answer.text,
                    "citations": [c.model_dump() for c in answer.citations],
                    "agentSteps": [s.model_dump() for s in answer.steps],
                    "status": answer.status,
                    "createdAt": utc_now_iso(),
                }
            )
            chat_doc["updatedAt"] = utc_now_iso()
            combined = f"{chat_doc.get('title', '')} {user_text} {answer.text}"
            chat_doc["search_text"] = normalize_search_text(combined)[:2000]

    def list_chats(self, uid: str, course_id: str) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                dict(c)
                for c in self._chats.get(uid, {}).values()
                if c.get("courseId") == course_id
            ]
        items.sort(key=lambda c: (not c.get("pinned", False), c.get("updatedAt", "")), reverse=False)
        items.sort(key=lambda c: c.get("updatedAt", ""), reverse=True)
        items.sort(key=lambda c: bool(c.get("pinned", False)), reverse=True)
        return items

    def get_chat(self, uid: str, chat_id: str) -> dict[str, Any] | None:
        with self._lock:
            chat_doc = self._chats.get(uid, {}).get(chat_id)
            if chat_doc is None:
                return None
            msgs = list(self._chat_messages.get((uid, chat_id), []))
            return {**chat_doc, "messages": msgs}

    def update_chat(
        self,
        uid: str,
        chat_id: str,
        *,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            chat_doc = self._chats.get(uid, {}).get(chat_id)
            if chat_doc is None:
                return None
            if title is not None:
                chat_doc["title"] = title.strip() or chat_doc["title"]
                chat_doc["search_text"] = normalize_search_text(
                    f"{chat_doc['title']} {chat_doc.get('search_text', '')}"
                )[:2000]
            if pinned is not None:
                chat_doc["pinned"] = bool(pinned)
            chat_doc["updatedAt"] = utc_now_iso()
            return dict(chat_doc)

    def delete_chat(self, uid: str, chat_id: str) -> bool:
        with self._lock:
            user_chats = self._chats.get(uid, {})
            if chat_id not in user_chats:
                return False
            del user_chats[chat_id]
            self._chat_messages.pop((uid, chat_id), None)
            return True

    def save_quiz_session(
        self,
        *,
        uid: str,
        course_id: str,
        quiz_id: str,
        questions: list[QuizQuestion],
    ) -> None:
        with self._lock:
            self._quiz_index[(uid, quiz_id)] = course_id
            store = self._stores.get((uid, course_id))
            if store is not None:
                store.save_quiz_questions(questions)

    def find_quiz_course(self, uid: str, quiz_id: str) -> str | None:
        with self._lock:
            return self._quiz_index.get((uid, quiz_id))

    def save_answer(
        self,
        *,
        uid: str,
        course_id: str,
        title: str,
        text: str,
        citations: list[Citation],
    ) -> dict[str, Any]:
        item = {
            "id": f"saved-{uuid.uuid4().hex[:10]}",
            "courseId": course_id,
            "title": title,
            "text": text,
            "citations": [c.model_dump() for c in citations],
            "search_text": normalize_search_text(f"{title} {text}"),
            "createdAt": utc_now_iso(),
        }
        with self._lock:
            self._saved_answers.setdefault((uid, course_id), []).append(item)
        return dict(item)

    def list_saved_answers(self, uid: str, course_id: str) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._saved_answers.get((uid, course_id), []))
        items.sort(key=lambda item: item.get("createdAt", ""), reverse=True)
        return items

    def search(
        self,
        *,
        uid: str,
        query: str,
        course_id: str | None = None,
        item_type: str | None = None,
        scan_limit: int = 50,
    ) -> list[dict[str, Any]]:
        return _execute_in_memory_search(
            query=query,
            courses=self.list_courses(uid)[:scan_limit],
            chats=[
                dict(c)
                for c in self._chats.get(uid, {}).values()
                if course_id is None or c.get("courseId") == course_id
            ][:scan_limit],
            saved_answers=[
                item
                for (u, cid), items in self._saved_answers.items()
                if u == uid and (course_id is None or cid == course_id)
                for item in items
            ][:scan_limit],
            course_id=course_id,
            item_type=item_type,
        )

    def consume_model_call(self, uid: str, daily_cap: int) -> tuple[bool, int]:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        key = (uid, today)
        with self._lock:
            current = self._daily_usage.get(key, 0)
            if current >= daily_cap:
                return False, _seconds_until_utc_midnight()
            self._daily_usage[key] = current + 1
            return True, 0


def _execute_in_memory_search(
    *,
    query: str,
    courses: list[dict[str, Any]],
    chats: list[dict[str, Any]],
    saved_answers: list[dict[str, Any]],
    course_id: str | None,
    item_type: str | None,
) -> list[dict[str, Any]]:
    """Score matching chapters, chats, and saved answers in memory with Unicode/Urdu support."""
    q_norm = normalize_search_text(query)
    if not q_norm:
        return []

    results: list[dict[str, Any]] = []

    if item_type in (None, "", "chapter"):
        for course in courses:
            cid = course["id"]
            if course_id and cid != course_id:
                continue
            for ch in course.get("chapters", []):
                title = str(ch.get("title", ""))
                score = _score_text_match(q_norm, normalize_search_text(title))
                if score > 0:
                    results.append(
                        {
                            "type": "chapter",
                            "title": title,
                            "snippet": f"{course.get('title', '')} — pp. {ch.get('start_page')}-{ch.get('end_page')}",
                            "target": f"/courses/{cid}?chapter={ch.get('id')}",
                            "course_id": cid,
                            "score": round(score, 4),
                        }
                    )

    if item_type in (None, "", "chat"):
        for chat in chats:
            cid = chat.get("courseId", "")
            if course_id and cid != course_id:
                continue
            haystack = str(chat.get("search_text") or normalize_search_text(chat.get("title", "")))
            score = _score_text_match(q_norm, haystack)
            if score > 0:
                results.append(
                    {
                        "type": "chat",
                        "title": str(chat.get("title", "Chat")),
                        "snippet": _make_snippet(haystack, q_norm),
                        "target": f"/courses/{cid}?tab=chat&chatId={chat.get('id')}",
                        "course_id": cid,
                        "score": round(score, 4),
                    }
                )

    if item_type in (None, "", "saved"):
        for saved in saved_answers:
            cid = saved.get("courseId", "")
            if course_id and cid != course_id:
                continue
            haystack = str(
                saved.get("search_text")
                or normalize_search_text(f"{saved.get('title', '')} {saved.get('text', '')}")
            )
            score = _score_text_match(q_norm, haystack)
            if score > 0:
                results.append(
                    {
                        "type": "saved",
                        "title": str(saved.get("title", "Saved Answer")),
                        "snippet": _make_snippet(str(saved.get("text", "")), q_norm),
                        "target": f"/courses/{cid}?tab=saved&savedId={saved.get('id')}",
                        "course_id": cid,
                        "score": round(score, 4),
                    }
                )

    results.sort(key=lambda r: r["score"], reverse=True)
    return results


class FirestoreRepository:
    """Cloud Firestore AppRepository scoped strictly to users/{uid}."""

    _COURSE_SUBCOLLECTIONS = (
        "chunks",
        "quizzes",
        "quizAttempts",
        "plans",
        "savedAnswers",
    )

    def __init__(self, db: Any, chunk_cache_ttl_seconds: int = 300) -> None:
        self._db = db
        self._chunk_cache = ChunkCache(ttl_seconds=chunk_cache_ttl_seconds)

    def _user_ref(self, uid: str) -> Any:
        return self._db.collection("users").document(uid)

    def _course_ref(self, uid: str, course_id: str) -> Any:
        return self._user_ref(uid).collection("courses").document(course_id)

    def _delete_collection(self, collection_ref: Any, batch_size: int = FIRESTORE_BATCH_LIMIT) -> None:
        docs = list(collection_ref.limit(batch_size).stream())
        while docs:
            batch = self._db.batch()
            for doc in docs:
                batch.delete(doc.reference)
            batch.commit()
            docs = list(collection_ref.limit(batch_size).stream())

    def count_courses(self, uid: str) -> int:
        return sum(1 for _ in self._user_ref(uid).collection("courses").stream())

    def count_active_ingests(self, uid: str) -> int:
        docs = (
            self._user_ref(uid)
            .collection("courses")
            .where("status", "==", "processing")
            .stream()
        )
        return sum(1 for _ in docs)

    def create_course(
        self,
        *,
        uid: str,
        course_id: str,
        title: str,
        file_name: str,
        ttl_days: int | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=ttl_days)) if ttl_days else None
        doc = {
            "id": course_id,
            "title": title,
            "fileName": file_name,
            "status": "processing",
            "errorMessage": None,
            "chapters": [],
            "pageCount": 0,
            "chunkCount": 0,
            "warnings": [],
            "createdAt": now.isoformat(),
            "expiresAt": expires_at,
        }
        self._course_ref(uid, course_id).set(doc)
        return doc

    def complete_course_ingest(
        self,
        *,
        uid: str,
        course_id: str,
        result: IngestResult,
    ) -> None:
        course_doc = self.get_course(uid, course_id)
        if course_doc is None:
            return
        store = FirestoreCourseStore(
            db=self._db,
            uid=uid,
            course_id=course_id,
            course_doc=course_doc,
            chunk_cache=self._chunk_cache,
        )
        store.save_chunks_batched(result.chunks)
        self._course_ref(uid, course_id).update(
            {
                "status": "ready",
                "errorMessage": None,
                "chapters": [ch.model_dump() for ch in result.chapters],
                "pageCount": result.page_count,
                "chunkCount": len(result.chunks),
                "warnings": list(result.warnings),
            }
        )

    def fail_course_ingest(self, *, uid: str, course_id: str, error_message: str) -> None:
        self._course_ref(uid, course_id).update(
            {"status": "failed", "errorMessage": error_message}
        )

    def list_courses(self, uid: str) -> list[dict[str, Any]]:
        docs = self._user_ref(uid).collection("courses").stream()
        courses = [doc.to_dict() or {} for doc in docs]
        courses.sort(key=lambda c: c.get("createdAt", ""), reverse=True)
        return courses

    def get_course(self, uid: str, course_id: str) -> dict[str, Any] | None:
        snap = self._course_ref(uid, course_id).get()
        if not snap.exists:
            return None
        return snap.to_dict() or {}

    def delete_course(self, uid: str, course_id: str) -> bool:
        course_ref = self._course_ref(uid, course_id)
        snap = course_ref.get()
        if not snap.exists:
            return False

        # Delete chats and their nested messages subcollections
        for chat_doc in course_ref.collection("chats").stream():
            self._delete_collection(chat_doc.reference.collection("messages"))
            chat_doc.reference.delete()

        for sub in self._COURSE_SUBCOLLECTIONS:
            self._delete_collection(course_ref.collection(sub))

        course_ref.delete()
        self._chunk_cache.invalidate(uid, course_id)
        return True

    def get_course_store(self, uid: str, course_id: str) -> CourseStore | None:
        course_doc = self.get_course(uid, course_id)
        if course_doc is None:
            return None
        return FirestoreCourseStore(
            db=self._db,
            uid=uid,
            course_id=course_id,
            course_doc=course_doc,
            chunk_cache=self._chunk_cache,
        )

    def create_or_get_chat(
        self,
        *,
        uid: str,
        course_id: str,
        chat_id: str | None,
        title: str,
        mode: str,
    ) -> dict[str, Any]:
        chats_col = self._course_ref(uid, course_id).collection("chats")
        if chat_id:
            snap = chats_col.document(chat_id).get()
            if snap.exists:
                return snap.to_dict() or {}

        resolved_id = chat_id or f"chat-{uuid.uuid4().hex[:10]}"
        now = utc_now_iso()
        chat_doc = {
            "id": resolved_id,
            "courseId": course_id,
            "title": title[:100] or "New Chat",
            "pinned": False,
            "mode": mode,
            "createdAt": now,
            "updatedAt": now,
            "search_text": normalize_search_text(title),
        }
        chats_col.document(resolved_id).set(chat_doc)
        return chat_doc

    def append_chat_exchange(
        self,
        *,
        uid: str,
        course_id: str,
        chat_id: str,
        user_text: str,
        answer: AgentAnswer,
    ) -> None:
        chat_ref = self._course_ref(uid, course_id).collection("chats").document(chat_id)
        snap = chat_ref.get()
        if not snap.exists:
            return
        chat_data = snap.to_dict() or {}
        msgs_col = chat_ref.collection("messages")
        batch = self._db.batch()
        user_msg_id = f"msg-{uuid.uuid4().hex[:8]}"
        asst_msg_id = f"msg-{uuid.uuid4().hex[:8]}"
        batch.set(
            msgs_col.document(user_msg_id),
            {
                "id": user_msg_id,
                "role": "user",
                "text": user_text,
                "citations": [],
                "agentSteps": [],
                "status": "ok",
                "createdAt": utc_now_iso(),
            },
        )
        batch.set(
            msgs_col.document(asst_msg_id),
            {
                "id": asst_msg_id,
                "role": "assistant",
                "text": answer.text,
                "citations": [c.model_dump() for c in answer.citations],
                "agentSteps": [s.model_dump() for s in answer.steps],
                "status": answer.status,
                "createdAt": utc_now_iso(),
            },
        )
        combined = f"{chat_data.get('title', '')} {user_text} {answer.text}"
        batch.update(
            chat_ref,
            {
                "updatedAt": utc_now_iso(),
                "search_text": normalize_search_text(combined)[:2000],
            },
        )
        batch.commit()

    def list_chats(self, uid: str, course_id: str) -> list[dict[str, Any]]:
        docs = self._course_ref(uid, course_id).collection("chats").stream()
        items = [doc.to_dict() or {} for doc in docs]
        items.sort(key=lambda c: c.get("updatedAt", ""), reverse=True)
        items.sort(key=lambda c: bool(c.get("pinned", False)), reverse=True)
        return items

    def _find_chat_ref(self, uid: str, chat_id: str) -> tuple[str, Any, dict[str, Any]] | None:
        for course_doc in self._user_ref(uid).collection("courses").stream():
            chat_ref = course_doc.reference.collection("chats").document(chat_id)
            snap = chat_ref.get()
            if snap.exists:
                return course_doc.id, chat_ref, snap.to_dict() or {}
        return None

    def get_chat(self, uid: str, chat_id: str) -> dict[str, Any] | None:
        found = self._find_chat_ref(uid, chat_id)
        if found is None:
            return None
        _, chat_ref, chat_data = found
        msgs = [m.to_dict() or {} for m in chat_ref.collection("messages").stream()]
        msgs.sort(key=lambda m: m.get("createdAt", ""))
        return {**chat_data, "messages": msgs}

    def update_chat(
        self,
        uid: str,
        chat_id: str,
        *,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> dict[str, Any] | None:
        found = self._find_chat_ref(uid, chat_id)
        if found is None:
            return None
        _, chat_ref, chat_data = found
        updates: dict[str, Any] = {"updatedAt": utc_now_iso()}
        if title is not None:
            clean_title = title.strip() or chat_data.get("title", "Chat")
            updates["title"] = clean_title
            updates["search_text"] = normalize_search_text(
                f"{clean_title} {chat_data.get('search_text', '')}"
            )[:2000]
        if pinned is not None:
            updates["pinned"] = bool(pinned)
        chat_ref.update(updates)
        return {**chat_data, **updates}

    def delete_chat(self, uid: str, chat_id: str) -> bool:
        found = self._find_chat_ref(uid, chat_id)
        if found is None:
            return False
        _, chat_ref, _ = found
        self._delete_collection(chat_ref.collection("messages"))
        chat_ref.delete()
        return True

    def save_quiz_session(
        self,
        *,
        uid: str,
        course_id: str,
        quiz_id: str,
        questions: list[QuizQuestion],
    ) -> None:
        course_doc = self.get_course(uid, course_id)
        if course_doc is None:
            return
        store = FirestoreCourseStore(
            db=self._db,
            uid=uid,
            course_id=course_id,
            course_doc=course_doc,
            chunk_cache=self._chunk_cache,
        )
        store.save_quiz_questions(questions, quiz_id=quiz_id)

    def find_quiz_course(self, uid: str, quiz_id: str) -> str | None:
        for course_doc in self._user_ref(uid).collection("courses").stream():
            snap = course_doc.reference.collection("quizzes").document(quiz_id).get()
            if snap.exists:
                return course_doc.id
        return None

    def save_answer(
        self,
        *,
        uid: str,
        course_id: str,
        title: str,
        text: str,
        citations: list[Citation],
    ) -> dict[str, Any]:
        saved_id = f"saved-{uuid.uuid4().hex[:10]}"
        item = {
            "id": saved_id,
            "courseId": course_id,
            "title": title,
            "text": text,
            "citations": [c.model_dump() for c in citations],
            "search_text": normalize_search_text(f"{title} {text}"),
            "createdAt": utc_now_iso(),
        }
        self._course_ref(uid, course_id).collection("savedAnswers").document(saved_id).set(item)
        return item

    def list_saved_answers(self, uid: str, course_id: str) -> list[dict[str, Any]]:
        docs = self._course_ref(uid, course_id).collection("savedAnswers").stream()
        items = [doc.to_dict() or {} for doc in docs]
        items.sort(key=lambda item: item.get("createdAt", ""), reverse=True)
        return items

    def search(
        self,
        *,
        uid: str,
        query: str,
        course_id: str | None = None,
        item_type: str | None = None,
        scan_limit: int = 50,
    ) -> list[dict[str, Any]]:
        courses = self.list_courses(uid)[:scan_limit]
        target_courses = [c for c in courses if course_id is None or c["id"] == course_id]
        chats: list[dict[str, Any]] = []
        saved_answers: list[dict[str, Any]] = []

        for c in target_courses:
            cid = c["id"]
            if item_type in (None, "", "chat") and len(chats) < scan_limit:
                for chat_doc in (
                    self._course_ref(uid, cid).collection("chats").limit(scan_limit).stream()
                ):
                    chats.append(chat_doc.to_dict() or {})
            if item_type in (None, "", "saved") and len(saved_answers) < scan_limit:
                for saved_doc in (
                    self._course_ref(uid, cid)
                    .collection("savedAnswers")
                    .limit(scan_limit)
                    .stream()
                ):
                    saved_answers.append(saved_doc.to_dict() or {})

        return _execute_in_memory_search(
            query=query,
            courses=courses,
            chats=chats[:scan_limit],
            saved_answers=saved_answers[:scan_limit],
            course_id=course_id,
            item_type=item_type,
        )

    def consume_model_call(self, uid: str, daily_cap: int) -> tuple[bool, int]:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        usage_ref = self._user_ref(uid).collection("usage").document(today)
        transaction = self._db.transaction()

        @fb_firestore.transactional
        def _increment_if_under_cap(tx: Any) -> bool:
            snap = usage_ref.get(transaction=tx)
            current = int((snap.to_dict() or {}).get("count", 0)) if snap.exists else 0
            if current >= daily_cap:
                return False
            tx.set(usage_ref, {"count": current + 1, "date": today}, merge=True)
            return True

        allowed = _increment_if_under_cap(transaction)
        if not allowed:
            return False, _seconds_until_utc_midnight()
        return True, 0
