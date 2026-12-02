"""Citation and claim verification checker agent for Raahnuma."""

from __future__ import annotations

import re
import time
from typing import Any, Callable

from app.agents.llm import (
    generate_structured_with_retry,
    resolve_gemini_client,
    resolve_gemini_model,
)
from app.agents.prompts import build_checker_prompt
from app.agents.schemas import (
    AgentAnswer,
    AgentStatus,
    AgentStep,
    CheckerReport,
    Citation,
    ClaimCheck,
    RetrievedChunkExcerpt,
)

_PAGE_REF_PATTERN = re.compile(
    r"\b(?:pp?\.?|pages?)\s*(\d{1,4})(?:\s*[-\u2013\u2014]\s*(\d{1,4}))?",
    re.IGNORECASE,
)
_CHUNK_ID_PATTERN = re.compile(r"\bch-\d+-chunk-\d+\b")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?۔؟])\s+")


def extract_cited_pages(text: str) -> set[int]:
    """Extract all 1-indexed page numbers cited in text (expanding small page ranges)."""
    pages: set[int] = set()
    for match in _PAGE_REF_PATTERN.finditer(text):
        start = int(match.group(1))
        end_raw = match.group(2)
        if end_raw:
            end = int(end_raw)
            if end >= start and (end - start) <= 20:
                pages.update(range(start, end + 1))
            else:
                pages.add(start)
                pages.add(end)
        else:
            pages.add(start)
    return pages


def extract_cited_chunk_ids(text: str) -> set[str]:
    """Extract explicit chunk IDs mentioned in draft text."""
    return set(_CHUNK_ID_PATTERN.findall(text))


def _find_deterministic_issues(
    draft_text: str,
    excerpts: list[RetrievedChunkExcerpt],
    report: CheckerReport,
) -> list[str]:
    """Verify deterministically that every cited page and chunk_id exists in retrieved chunks."""
    valid_pages = {p for ex in excerpts for p in ex.pages}
    valid_chunk_ids = {ex.chunk_id for ex in excerpts}
    issues: list[str] = []

    cited_pages = extract_cited_pages(draft_text)
    for claim in report.claims:
        cited_pages.update(claim.cited_pages)

    fabricated_pages = sorted(p for p in cited_pages if p not in valid_pages)
    if fabricated_pages:
        issues.append(
            f"Fabricated or unretrieved page citation(s): {fabricated_pages}. "
            f"Valid retrieved pages are: {sorted(valid_pages)}."
        )

    cited_chunks = extract_cited_chunk_ids(draft_text)
    invalid_chunks = sorted(cid for cid in cited_chunks if cid not in valid_chunk_ids)
    if invalid_chunks:
        issues.append(f"Referenced unknown chunk_id(s): {invalid_chunks}.")

    return issues


def _build_citations(
    text: str,
    excerpts: list[RetrievedChunkExcerpt],
) -> list[Citation]:
    """Build verified Citation objects strictly from retrieved excerpts matching cited pages."""
    if not excerpts:
        return []
    cited_pages = extract_cited_pages(text)
    cited_chunk_ids = extract_cited_chunk_ids(text)

    matched: list[Citation] = []
    seen_ids: set[str] = set()
    for ex in excerpts:
        if ex.chunk_id in seen_ids:
            continue
        page_overlap = sorted(p for p in ex.pages if p in cited_pages)
        if ex.chunk_id in cited_chunk_ids or page_overlap:
            matched.append(
                Citation(
                    chunk_id=ex.chunk_id,
                    file_name=ex.file_name,
                    pages=page_overlap or list(ex.pages),
                )
            )
            seen_ids.add(ex.chunk_id)

    return matched


def _remove_unsupported_claims(
    text: str,
    bad_claims: list[ClaimCheck],
    valid_pages: set[int],
) -> tuple[str, bool]:
    """Remove sentences containing unsupported/uncited claims or fabricated page refs."""
    if not text.strip():
        return text, False

    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text.strip()) if s.strip()]
    if not sentences:
        return text, False

    bad_claim_texts = [c.claim.strip().lower() for c in bad_claims if c.claim.strip()]
    kept: list[str] = []
    removed_count = 0

    for sent in sentences:
        sent_lower = sent.lower()
        sent_pages = extract_cited_pages(sent)
        has_fabricated_page = any(p not in valid_pages for p in sent_pages)
        matches_bad_claim = any(
            claim_txt in sent_lower or sent_lower in claim_txt
            for claim_txt in bad_claim_texts
        )
        if has_fabricated_page or matches_bad_claim:
            removed_count += 1
            continue
        kept.append(sent)

    cleaned = " ".join(kept).strip()
    substantial_loss = (
        removed_count > 0
        and (
            not cleaned
            or (removed_count / len(sentences)) > 0.30
            or len(cleaned) < len(text.strip()) * 0.60
        )
    )
    if not cleaned:
        cleaned = "not found in your files"
    return cleaned, substantial_loss


class CitationChecker:
    """Separate Gemini-backed + deterministic checker verifying every answer before display."""

    def __init__(
        self,
        *,
        genai_client: Any | None = None,
        gemini_model: str | None = None,
    ) -> None:
        self.genai_client = genai_client
        self.gemini_model = gemini_model

    def check_draft(
        self,
        draft_text: str,
        excerpts: list[RetrievedChunkExcerpt],
        *,
        deadline: float | None = None,
    ) -> tuple[CheckerReport, list[str]]:
        """Run Gemini claim verification + deterministic page/chunk validation."""
        client = resolve_gemini_client(self.genai_client)
        model = resolve_gemini_model(self.gemini_model)
        prompt = build_checker_prompt(draft_text, excerpts)
        report = generate_structured_with_retry(
            client=client,
            model=model,
            contents=prompt,
            schema=CheckerReport,
            temperature=0.0,
            deadline=deadline,
        )

        valid_pages = {p for ex in excerpts for p in ex.pages}
        normalized_claims: list[ClaimCheck] = []
        for claim in report.claims:
            if claim.cited_pages and any(p not in valid_pages for p in claim.cited_pages):
                normalized_claims.append(
                    ClaimCheck(
                        claim=claim.claim,
                        status="unsupported",
                        cited_pages=claim.cited_pages,
                        reason=claim.reason or "Cited page not present in retrieved excerpts.",
                    )
                )
            else:
                normalized_claims.append(claim)

        normalized_report = CheckerReport(claims=normalized_claims)
        issues = _find_deterministic_issues(draft_text, excerpts, normalized_report)
        for claim in normalized_report.claims:
            if claim.status in ("unsupported", "uncited"):
                issues.append(f"{claim.status.upper()} claim: {claim.claim}")

        return normalized_report, issues

    def verify_and_finalize(
        self,
        *,
        draft_text: str,
        excerpts: list[RetrievedChunkExcerpt],
        steps: list[AgentStep],
        base_status: AgentStatus,
        repair_callback: Callable[[list[str]], str] | None = None,
        deadline: float | None = None,
    ) -> AgentAnswer:
        """Verify draft, trigger at most one repair on issues, then remove remaining unsupported claims."""
        current_text = draft_text.strip()
        valid_pages = {p for ex in excerpts for p in ex.pages}

        start = time.monotonic()
        report, issues = self.check_draft(current_text, excerpts, deadline=deadline)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        steps.append(
            AgentStep(
                step_type="check",
                description=(
                    f"Checked {len(report.claims)} claim(s) against {len(excerpts)} excerpt(s); "
                    f"found {len(issues)} issue(s)."
                ),
                duration_ms=elapsed_ms,
            )
        )

        if not issues:
            citations = _build_citations(current_text, excerpts)
            return AgentAnswer(
                text=current_text,
                citations=citations,
                steps=steps,
                status=base_status,
                checked=True,
            )

        # Trigger at most one repair attempt
        if repair_callback is not None:
            repair_start = time.monotonic()
            current_text = repair_callback(issues).strip()
            repair_ms = int((time.monotonic() - repair_start) * 1000)
            steps.append(
                AgentStep(
                    step_type="repair",
                    description=f"Requested one repair pass for {len(issues)} citation/support issue(s).",
                    duration_ms=repair_ms,
                )
            )

            recheck_start = time.monotonic()
            report, issues = self.check_draft(current_text, excerpts, deadline=deadline)
            recheck_ms = int((time.monotonic() - recheck_start) * 1000)
            steps.append(
                AgentStep(
                    step_type="check",
                    description=(
                        f"Re-checked repaired answer ({len(report.claims)} claim(s)); "
                        f"remaining issues: {len(issues)}."
                    ),
                    duration_ms=recheck_ms,
                )
            )

        final_status: AgentStatus = base_status
        if issues:
            bad_claims = [c for c in report.claims if c.status in ("unsupported", "uncited")]
            current_text, substantial_loss = _remove_unsupported_claims(
                current_text, bad_claims, valid_pages
            )
            if substantial_loss or not current_text.strip():
                final_status = "unverified"

        citations = _build_citations(current_text, excerpts)
        return AgentAnswer(
            text=current_text,
            citations=citations,
            steps=steps,
            status=final_status,
            checked=True,
        )
