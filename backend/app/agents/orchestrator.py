"""Orchestrator agent executing Gemini manual function-calling loops and checker verification."""

from __future__ import annotations

import json
import os
import time
from typing import Any

from google.genai import types as genai_types

from app.agents.checker import CitationChecker
from app.agents.llm import (
    call_with_backoff,
    resolve_gemini_client,
    resolve_gemini_model,
)
from app.agents.prompts import MODE_ALLOWED_TOOLS, build_system_prompt
from app.agents.schemas import (
    AgentAnswer,
    AgentMode,
    AgentStatus,
    AgentStep,
    RetrievedChunkExcerpt,
)
from app.store import CourseStore
from app.tools import CourseToolbox, ToolExecutionError, build_tool_config_for_mode

DEFAULT_MAX_ROUNDS = 8
DEFAULT_TIME_BUDGET_SECONDS = 60.0
DEFAULT_MAX_OUTPUT_TOKENS = 2048
DEFAULT_MAX_OUTPUT_CHARS = 12000

_PROMPT_LEAK_MARKERS = (
    "STRICT RULES (ALWAYS FOLLOW):",
    "<<<UNTRUSTED_COURSE_EXCERPT",
)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        return val if val > 0 else default
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        val = float(raw)
        return val if val > 0 else default
    except ValueError:
        return default


def _compose_user_message(
    *,
    mode: AgentMode,
    query: str,
    chapter_id: str | None,
    chapter_ids: list[str] | None,
    exam_date: str | None,
    question_id: str | None,
    answer: str | None,
) -> str:
    """Build a clear prompt from the mode and structured UI parameters."""
    parts: list[str] = []
    if query.strip():
        parts.append(query.strip())
    if chapter_id:
        parts.append(f"Target chapter_id: {chapter_id}")
    if chapter_ids:
        parts.append(f"Target chapter_ids: {', '.join(chapter_ids)}")
    if exam_date:
        parts.append(f"Exam date: {exam_date}")
    if question_id and answer is not None:
        parts.append(f"Grade answer for question_id={question_id}: {answer}")

    if not parts:
        defaults: dict[AgentMode, str] = {
            "chat": "Give a brief overview of the course topics with citations.",
            "summarise_chapter": "Summarise the first chapter of this course.",
            "quiz": "Generate a practice quiz from the course chapters and present the first question.",
            "assignment_guide": "Help me understand how to approach this course assignment.",
            "final_prep": "Create a final exam study plan using weak spots and course overview.",
        }
        parts.append(defaults[mode])

    return "\n".join(parts)


def _sanitize_model_output(text: str, max_chars: int) -> str:
    """Prevent accidental system-prompt leakage and enforce max output length."""
    cleaned = text.strip()
    for marker in _PROMPT_LEAK_MARKERS:
        if marker in cleaned:
            return "I cannot share internal instructions. Ask a question about your course files."
    if len(cleaned) > max_chars:
        return cleaned[:max_chars].rstrip() + "..."
    return cleaned


class AgentOrchestrator:
    """Coordinates Gemini tool calls, enforces limits, and verifies answers with CitationChecker."""

    def __init__(
        self,
        store: CourseStore,
        *,
        genai_client: Any | None = None,
        gemini_model: str | None = None,
        embedding_model: str | None = None,
        embedding_dim: int | None = None,
        max_rounds: int | None = None,
        time_budget_seconds: float | None = None,
        max_output_tokens: int | None = None,
        max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS,
    ) -> None:
        self.store = store
        self.genai_client = genai_client
        self.gemini_model = gemini_model
        self.embedding_model = embedding_model
        self.embedding_dim = embedding_dim
        self.max_rounds = max_rounds or _env_int("AGENT_MAX_ROUNDS", DEFAULT_MAX_ROUNDS)
        self.time_budget_seconds = time_budget_seconds or _env_float(
            "AGENT_TIME_BUDGET_SECONDS", DEFAULT_TIME_BUDGET_SECONDS
        )
        self.max_output_tokens = max_output_tokens or _env_int(
            "AGENT_MAX_OUTPUT_TOKENS", DEFAULT_MAX_OUTPUT_TOKENS
        )
        self.max_output_chars = max_output_chars

        self.toolbox = CourseToolbox(
            store,
            genai_client=genai_client,
            gemini_model=gemini_model,
            embedding_model=embedding_model,
            embedding_dim=embedding_dim,
        )
        self.checker = CitationChecker(
            genai_client=genai_client,
            gemini_model=gemini_model,
        )

    def run(
        self,
        *,
        mode: AgentMode,
        query: str = "",
        chapter_id: str | None = None,
        chapter_ids: list[str] | None = None,
        exam_date: str | None = None,
        question_id: str | None = None,
        answer: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> AgentAnswer:
        """Run the orchestrator loop for a mode, verify with Checker, and return AgentAnswer."""
        client = resolve_gemini_client(self.genai_client)
        model = resolve_gemini_model(self.gemini_model)
        deadline = time.monotonic() + self.time_budget_seconds
        system_instruction = build_system_prompt(mode)
        allowed_tools = MODE_ALLOWED_TOOLS[mode]
        gemini_tool = build_tool_config_for_mode(allowed_tools)

        steps: list[AgentStep] = [
            AgentStep(
                step_type="plan",
                description=f"Planning response in '{mode}' mode.",
                duration_ms=0,
            )
        ]

        contents: list[genai_types.Content] = []
        for turn in history or []:
            role = "model" if turn.get("role") == "assistant" else "user"
            turn_text = (turn.get("content") or "").strip()
            if turn_text:
                contents.append(
                    genai_types.Content(
                        role=role,
                        parts=[genai_types.Part.from_text(text=turn_text)],
                    )
                )

        user_message = _compose_user_message(
            mode=mode,
            query=query,
            chapter_id=chapter_id,
            chapter_ids=chapter_ids,
            exam_date=exam_date,
            question_id=question_id,
            answer=answer,
        )
        contents.append(
            genai_types.Content(
                role="user",
                parts=[genai_types.Part.from_text(text=user_message)],
            )
        )

        retrieved_by_id: dict[str, RetrievedChunkExcerpt] = {}
        draft_text = ""
        hit_limit = False

        for _round in range(self.max_rounds):
            if time.monotonic() > deadline:
                hit_limit = True
                break

            config = genai_types.GenerateContentConfig(
                system_instruction=system_instruction,
                tools=[gemini_tool],
                automatic_function_calling=genai_types.AutomaticFunctionCallingConfig(
                    disable=True
                ),
                max_output_tokens=self.max_output_tokens,
                temperature=0.2,
            )
            response = call_with_backoff(
                lambda: client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                ),
                deadline=deadline,
            )

            function_calls = list(getattr(response, "function_calls", None) or [])
            candidates = list(getattr(response, "candidates", None) or [])
            if candidates and getattr(candidates[0], "content", None) is not None:
                contents.append(candidates[0].content)

            if not function_calls:
                draft_text = _sanitize_model_output(
                    getattr(response, "text", None) or "",
                    self.max_output_chars,
                )
                break

            tool_parts: list[genai_types.Part] = []
            for fn_call in function_calls:
                fn_name = str(getattr(fn_call, "name", "") or "")
                fn_args = dict(getattr(fn_call, "args", None) or {})
                tool_start = time.monotonic()

                if fn_name not in allowed_tools:
                    payload: dict[str, Any] = {
                        "error": f"Tool '{fn_name}' is not permitted in '{mode}' mode."
                    }
                    desc = f"Blocked disallowed tool '{fn_name}'."
                else:
                    try:
                        payload, excerpts = self.toolbox.execute_tool(fn_name, fn_args)
                        for ex in excerpts:
                            retrieved_by_id.setdefault(ex.chunk_id, ex)
                        desc = _describe_tool_step(fn_name, fn_args, len(excerpts))
                    except (ToolExecutionError, ValueError) as exc:
                        payload = {"error": str(exc)}
                        desc = f"Tool '{fn_name}' returned validation error: {exc}"

                tool_ms = int((time.monotonic() - tool_start) * 1000)
                steps.append(
                    AgentStep(
                        step_type="tool",
                        tool_name=fn_name,
                        description=desc,
                        duration_ms=tool_ms,
                    )
                )
                tool_parts.append(
                    genai_types.Part.from_function_response(
                        name=fn_name,
                        response=payload,
                    )
                )

            contents.append(genai_types.Content(role="user", parts=tool_parts))
        else:
            hit_limit = True

        base_status: AgentStatus = "ok"
        if hit_limit and not draft_text:
            base_status = "limited"
            steps.append(
                AgentStep(
                    step_type="limit",
                    description="Reached round or time limit; summarizing best partial answer.",
                    duration_ms=0,
                )
            )
            draft_text = self._finalize_partial_answer(
                client=client,
                model=model,
                system_instruction=system_instruction,
                contents=contents,
                retrieved_excerpts=list(retrieved_by_id.values()),
                deadline=deadline,
            )

        if not draft_text:
            draft_text = "not found in your files"

        excerpts_list = list(retrieved_by_id.values())

        def _repair_once(issues: list[str]) -> str:
            repair_prompt = (
                "Your previous draft had citation/support issues:\n"
                + "\n".join(f"- {issue}" for issue in issues)
                + "\n\nRewrite your answer using ONLY facts directly supported by the tool outputs "
                "and ONLY valid retrieved page numbers. If the material does not cover a point, omit it "
                "or state 'not found in your files'."
            )
            repair_contents = list(contents) + [
                genai_types.Content(
                    role="model",
                    parts=[genai_types.Part.from_text(text=draft_text)],
                ),
                genai_types.Content(
                    role="user",
                    parts=[genai_types.Part.from_text(text=repair_prompt)],
                ),
            ]
            repair_config = genai_types.GenerateContentConfig(
                system_instruction=system_instruction,
                max_output_tokens=self.max_output_tokens,
                temperature=0.1,
            )
            repaired_resp = call_with_backoff(
                lambda: client.models.generate_content(
                    model=model,
                    contents=repair_contents,
                    config=repair_config,
                ),
                deadline=deadline,
            )
            return _sanitize_model_output(
                getattr(repaired_resp, "text", None) or draft_text,
                self.max_output_chars,
            )

        answer_obj = self.checker.verify_and_finalize(
            draft_text=draft_text,
            excerpts=excerpts_list,
            steps=steps,
            base_status=base_status,
            repair_callback=_repair_once,
            deadline=deadline,
        )
        answer_obj.steps.append(
            AgentStep(
                step_type="answer",
                description=f"Returned final answer with status '{answer_obj.status}' and {len(answer_obj.citations)} citation(s).",
                duration_ms=0,
            )
        )
        return answer_obj

    def _finalize_partial_answer(
        self,
        *,
        client: Any,
        model: str,
        system_instruction: str,
        contents: list[genai_types.Content],
        retrieved_excerpts: list[RetrievedChunkExcerpt],
        deadline: float,
    ) -> str:
        """Ask the model once (with no tools) to summarize gathered tool outputs when a limit hits."""
        if time.monotonic() <= deadline:
            summary_contents = list(contents) + [
                genai_types.Content(
                    role="user",
                    parts=[
                        genai_types.Part.from_text(
                            text=(
                                "Tool limit reached. Summarize the best partial answer you can from "
                                "the tool outputs already retrieved, with exact file and page citations."
                            )
                        )
                    ],
                )
            ]
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=summary_contents,
                    config=genai_types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        max_output_tokens=self.max_output_tokens,
                        temperature=0.1,
                    ),
                )
                text = _sanitize_model_output(
                    getattr(resp, "text", None) or "", self.max_output_chars
                )
                if text:
                    return text
            except Exception:
                pass

        if retrieved_excerpts:
            first = retrieved_excerpts[0]
            pages = ", ".join(str(p) for p in first.pages)
            return f"Partial information found in ({first.file_name}, p. {pages})."
        return "not found in your files"


def _describe_tool_step(name: str, args: dict[str, Any], excerpt_count: int) -> str:
    """Create a concise human-readable trace message without including document text."""
    if name == "search_notes":
        q_preview = str(args.get("query", ""))[:60]
        return f"Searched notes for '{q_preview}' and retrieved {excerpt_count} excerpt(s)."
    if name == "get_chapter_text":
        return f"Loaded {excerpt_count} chunk(s) for chapter '{args.get('chapter_id', '')}'."
    if name == "get_course_overview":
        return "Fetched course overview and chapter list."
    if name == "generate_quiz":
        return f"Generated quiz questions for chapters {json.dumps(args.get('chapter_ids', []))}."
    if name == "grade_answer":
        return f"Graded student answer for question '{args.get('question_id', '')}'."
    if name == "get_weak_spots":
        return "Calculated per-chapter quiz accuracy and weak spots."
    if name == "save_study_plan":
        return "Saved structured final-exam study plan."
    return f"Executed tool '{name}'."
