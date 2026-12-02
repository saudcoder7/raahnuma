"""Pydantic data models for Raahnuma ingestion and downstream stages."""

from pydantic import BaseModel, Field


class Page(BaseModel):
    """Extracted text and scan status for a single PDF page."""

    number: int = Field(..., ge=1, description="1-indexed page number.")
    text: str = Field(default="", description="Normalized extracted text for this page.")
    is_scanned: bool = Field(
        default=False,
        description="True when the page has minimal extractable text but contains images.",
    )


class Chapter(BaseModel):
    """A contiguous, non-overlapping chapter or section within a course document."""

    id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    start_page: int = Field(..., ge=1)
    end_page: int = Field(..., ge=1)
    method: str = Field(
        ...,
        description=(
            "Detection method that produced this chapter "
            "(outline, heading_pattern, font_size, llm_fallback, slide_group, fixed_sections)."
        ),
    )


class Chunk(BaseModel):
    """A retrievable text chunk scoped to a single chapter with page citations."""

    id: str = Field(..., min_length=1)
    chapter_id: str = Field(..., min_length=1)
    chapter_title: str = Field(..., min_length=1)
    file_name: str = Field(..., min_length=1)
    pages: list[int] = Field(..., min_length=1)
    chunk_index: int = Field(..., ge=0)
    text: str = Field(..., min_length=1)
    embedding: list[float] = Field(default_factory=list)


class IngestResult(BaseModel):
    """Complete ingestion output for a course PDF."""

    file_name: str = Field(..., min_length=1)
    page_count: int = Field(..., ge=1)
    chapters: list[Chapter] = Field(default_factory=list)
    chunks: list[Chunk] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
