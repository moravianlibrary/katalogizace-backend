from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
from shared.models.domain.book import BookRecord, BookRecordInfo
from shared.models.marc.records import ExistingMarcRecord
from shared.models.workflow.state import (
    TaskState,
)
from shared.models.workflow.provenance import Step
from shared.models.workflow.image import BookImage
from typing import Annotated


class BookStatusResponse(BookRecordInfo):
    """Response model for book status queries."""

    image_classification: Optional[list[BookImage]] = None


class BookCreateResponse(BaseModel):
    """Response model for book creation."""

    book_id: str
    state: TaskState
    batch_id: Optional[str] = None
    created_at: datetime


class BookImageUploadResponse(BaseModel):
    """Response model for book image upload."""

    book_id: str
    image_id: str


class BookResultResponse(BookRecord):
    """Response model for book result queries."""

    # # Exclude this field from response
    images_bucket: Annotated[str, Field(exclude=True)]


class BookUploadResponse(BaseModel):
    """Response model for image upload."""

    book_id: str
    state: TaskState
    hatchet_workflow_id: str | None = None
    batch_id: str | None = None
    images: list[BookImage] = Field(default_factory=list)
    created_at: datetime


class BatchBooksResponse(BaseModel):
    """Response model for batch queries."""

    batch_id: str
    books: list[BookStatusResponse]
    total_count: int
    state_counts: dict[str, int] = Field(default_factory=dict)


class PaginatedBooksResponse(BaseModel):
    """Response model for paginated book list."""

    books: list[BookRecordInfo]
    total: int
    page: int
    page_size: int
    has_next: bool
    has_prev: bool


class ErrorResponse(BaseModel):
    """Standard error response."""

    error: str
    detail: str | None = None
    book_id: str | None = None


class CandidateProvenanceResponse(BaseModel):
    """Response model for candidate provenance."""

    book_id: str
    candidate_id: str
    provenance: list[Step] = Field(default_factory=list)


class SearchAuthorByNameResponse(BaseModel):
    """Response model for author search by name."""

    records: list[ExistingMarcRecord] = Field(default_factory=list)
    query: str


class PaginatedMARCSearchResponse(BaseModel):
    """Response model for paginated MARC search."""

    records: list[ExistingMarcRecord] = Field(default_factory=list)
    query: str
    total: int
    page: int
    total_pages: int
    has_next: bool
    has_prev: bool


class GetAuthorByIdResponse(BaseModel):
    """Response model for getting author by ID."""

    record: ExistingMarcRecord
