from pydantic import BaseModel, Field
from datetime import datetime
from typing import Any
from shared.models.schemas import TaskState, BookRecord, BookRecordInfo


class BookStatusResponse(BookRecordInfo):
    """Response model for book status queries."""

    pass


class BookResultResponse(BookRecord):
    """Response model for book result queries."""

    marc_record: dict[str, Any] | None = None


class BookUploadResponse(BaseModel):
    """Response model for image upload."""

    book_id: str
    state: TaskState
    hatchet_workflow_id: str | None = None
    batch_id: str | None = None
    image_ids: list[str] = Field(default_factory=list)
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
