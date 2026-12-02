"""CLI for manual testing of Raahnuma agents against an ingested result.json."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.agents.orchestrator import AgentOrchestrator
from app.agents.schemas import AgentMode
from app.models import IngestResult
from app.store import InMemoryCourseStore


def main(argv: list[str] | None = None) -> int:
    """Run: python -m app.agents.cli --result result.json --mode chat --q '...'."""
    load_dotenv()
    parser = argparse.ArgumentParser(description="Test Raahnuma agents on an ingested course JSON.")
    parser.add_argument("--result", type=Path, required=True, help="Path to IngestResult JSON file.")
    parser.add_argument(
        "--mode",
        type=str,
        default="chat",
        choices=["chat", "quiz", "summarise_chapter", "assignment_guide", "final_prep"],
        help="Agent mode.",
    )
    parser.add_argument("--q", type=str, default="", help="Student question or prompt.")
    parser.add_argument("--chapter-id", type=str, default=None, help="Optional chapter ID.")
    parser.add_argument("--exam-date", type=str, default=None, help="Optional exam date (YYYY-MM-DD).")
    args = parser.parse_args(argv)

    if not args.result.is_file():
        print(f"Error: File not found: {args.result}", file=sys.stderr)
        return 1

    ingest_result = IngestResult.model_validate_json(args.result.read_text(encoding="utf-8"))
    store = InMemoryCourseStore.from_ingest_result(ingest_result)
    orchestrator = AgentOrchestrator(store)

    mode: AgentMode = args.mode  # type: ignore[assignment]
    answer = orchestrator.run(
        mode=mode,
        query=args.q,
        chapter_id=args.chapter_id,
        exam_date=args.exam_date,
    )

    print(f"Status: {answer.status} | Checked: {answer.checked}\n")
    print("Answer:")
    print(answer.text)
    print("\nCitations:")
    if answer.citations:
        for cit in answer.citations:
            pages_str = ", ".join(str(p) for p in cit.pages)
            print(f"  - [{cit.chunk_id}] {cit.file_name} (p. {pages_str})")
    else:
        print("  (none)")

    print("\nAgent Steps:")
    for idx, step in enumerate(answer.steps, start=1):
        tool_tag = f" [{step.tool_name}]" if step.tool_name else ""
        print(f"  {idx}. ({step.step_type}{tool_tag}) {step.description} ({step.duration_ms}ms)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
