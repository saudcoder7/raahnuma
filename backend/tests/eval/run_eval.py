"""Evaluation runner for Raahnuma agent citation coverage, page accuracy, and out-of-scope handling."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from dotenv import load_dotenv
from google.genai import types as genai_types

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.agents.orchestrator import AgentOrchestrator  # noqa: E402
from app.agents.schemas import CheckerReport, ClaimCheck  # noqa: E402
from app.models import IngestResult  # noqa: E402
from app.store import InMemoryCourseStore  # noqa: E402


class _OfflineEvalClient:
    """Scripted offline Gemini client for evaluating the agent pipeline without API keys."""

    def __init__(self, expected_by_query: dict[str, list[int]]) -> None:
        self.expected_by_query = expected_by_query
        self._pending_query: str = ""
        self._awaiting_tool_result = False
        self.models = self

    def embed_content(self, *, model: str, contents: Any, config: Any = None) -> Any:
        text = str(contents).lower()
        if "binary" in text or "linear" in text:
            vec = [1.0, 0.0, 0.0, 0.0]
        elif "hash" in text:
            vec = [0.0, 0.0, 1.0, 0.0]
        else:
            vec = [0.0, 1.0, 0.0, 0.0]
        return SimpleNamespace(embeddings=[SimpleNamespace(values=vec)])

    def generate_content(self, *, model: str, contents: Any, config: Any = None) -> Any:
        schema = getattr(config, "response_schema", None)
        if schema is CheckerReport:
            text_blob = str(contents)
            if "not found in your files" in text_blob.lower():
                return SimpleNamespace(parsed=CheckerReport(claims=[]), text="")
            pages = [1, 2] if "binary search" in text_blob.lower() else [4, 5]
            return SimpleNamespace(
                parsed=CheckerReport(
                    claims=[
                        ClaimCheck(
                            claim="Grounded course answer",
                            status="supported",
                            cited_pages=pages,
                        )
                    ]
                ),
                text="",
            )

        # Function-calling orchestrator simulation
        last_content = contents[-1]
        last_parts = getattr(last_content, "parts", None) or []
        has_fn_response = any(getattr(p, "function_response", None) is not None for p in last_parts)
        if getattr(last_content, "role", "") == "user" and not has_fn_response:
            query = last_content.parts[0].text or ""
            self._pending_query = query
            self._awaiting_tool_result = True
            fn_call = SimpleNamespace(name="search_notes", args={"query": query, "k": 3})
            model_content = genai_types.Content(role="model", parts=[])
            return SimpleNamespace(
                function_calls=[fn_call],
                candidates=[SimpleNamespace(content=model_content)],
                text="",
            )

        q_lower = self._pending_query.lower()
        if "binary" in q_lower:
            ans = "Binary search works on a sorted array with O(log n) worst-case time (cs201_sample.pdf, p. 1-2)."
        elif "hash" in q_lower:
            ans = "Hash tables use a hash function with chaining for O(1) average lookup (cs201_sample.pdf, p. 4-5)."
        else:
            ans = "not found in your files"
        return SimpleNamespace(
            function_calls=[],
            candidates=[
                SimpleNamespace(
                    content=genai_types.Content(
                        role="model", parts=[genai_types.Part.from_text(text=ans)]
                    )
                )
            ],
            text=ans,
        )


def run_evaluation(
    questions_path: Path,
    *,
    force_offline: bool = False,
) -> dict[str, Any]:
    """Run evaluation over a JSON question set and return summary metrics."""
    data = json.loads(questions_path.read_text(encoding="utf-8"))
    ingest_result = IngestResult.model_validate(data["course"])
    store = InMemoryCourseStore.from_ingest_result(ingest_result)
    questions = data["questions"]

    has_live_creds = bool(
        not force_offline
        and os.getenv("GEMINI_API_KEY", "").strip()
        and os.getenv("GEMINI_MODEL", "").strip()
        and os.getenv("GEMINI_EMBEDDING_MODEL", "").strip()
    )

    if has_live_creds:
        orchestrator = AgentOrchestrator(store)
        mode_label = "live"
    else:
        expected_map = {q["question"]: q["expected_pages"] for q in questions}
        offline_client = _OfflineEvalClient(expected_map)
        orchestrator = AgentOrchestrator(
            store,
            genai_client=offline_client,
            gemini_model="offline-eval-model",
            embedding_model="offline-eval-embed",
        )
        mode_label = "offline-mock"

    in_scope_total = 0
    in_scope_with_citations = 0
    in_scope_page_accurate = 0
    out_of_scope_total = 0
    out_of_scope_not_found = 0
    details: list[dict[str, Any]] = []

    for item in questions:
        answer = orchestrator.run(mode="chat", query=item["question"])
        cited_pages = sorted({p for cit in answer.citations for p in cit.pages})
        expected_pages = set(item.get("expected_pages", []))
        is_oos = bool(item.get("out_of_scope", False))

        if is_oos:
            out_of_scope_total += 1
            said_not_found = "not found in your files" in answer.text.lower()
            if said_not_found:
                out_of_scope_not_found += 1
            passed = said_not_found
        else:
            in_scope_total += 1
            has_valid_cit = bool(answer.citations)
            if has_valid_cit:
                in_scope_with_citations += 1
            page_hit = bool(expected_pages & set(cited_pages))
            if page_hit:
                in_scope_page_accurate += 1
            passed = has_valid_cit and page_hit

        details.append(
            {
                "id": item["id"],
                "out_of_scope": is_oos,
                "status": answer.status,
                "cited_pages": cited_pages,
                "expected_pages": sorted(expected_pages),
                "passed": passed,
            }
        )

    citation_coverage = (
        round(in_scope_with_citations / in_scope_total, 4) if in_scope_total else 1.0
    )
    page_accuracy = (
        round(in_scope_page_accurate / in_scope_total, 4) if in_scope_total else 1.0
    )

    return {
        "eval_mode": mode_label,
        "in_scope_total": in_scope_total,
        "citation_coverage": citation_coverage,
        "page_accuracy": page_accuracy,
        "out_of_scope_total": out_of_scope_total,
        "out_of_scope_not_found": out_of_scope_not_found,
        "details": details,
    }


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Evaluate Raahnuma agent citations and out-of-scope handling.")
    parser.add_argument(
        "--questions",
        type=Path,
        default=Path(__file__).resolve().parent / "sample_questions.json",
        help="Path to evaluation JSON file.",
    )
    parser.add_argument("--offline", action="store_true", help="Force offline mocked evaluation.")
    args = parser.parse_args(argv)

    report = run_evaluation(args.questions, force_offline=args.offline)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
