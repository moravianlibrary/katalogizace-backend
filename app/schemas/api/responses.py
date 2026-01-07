from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
from app.schemas.schemas.book import BookRecord, BookRecordInfo
from app.schemas.MARC.records import ExistingMARCRecord
from app.schemas.workflow.state import ProcessState, RecordState
from app.schemas.workflow.provenance import Step
from app.schemas.workflow.image import BookImage
from typing import Annotated
from app.schemas.schemas.batch import Batch


class BookStatusResponse(BookRecordInfo):
    """Response model for book status queries."""

    ...


class BookCreateResponse(BaseModel):
    """Response model for book creation."""

    book_id: str
    process_state: ProcessState
    record_state: RecordState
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
    process_state: ProcessState
    record_state: RecordState
    hatchet_workflow_id: str | None = None
    batch_id: str | None = None
    images: list[BookImage] = Field(default_factory=list)
    created_at: datetime


class BatchCreateResponse(Batch):
    """Response model for batch creation."""

    ...


class PaginatedBatchesResponse(BaseModel):
    """Response model for returning multiple batches."""

    batches: list[Batch] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    has_next: bool
    has_prev: bool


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

    records: list[ExistingMARCRecord] = Field(default_factory=list)
    query: str


class PaginatedMARCSearchResponse(BaseModel):
    """Response model for paginated MARC search."""

    records: list[ExistingMARCRecord] = Field(default_factory=list)
    query: str
    total: int
    page: int
    total_pages: int
    has_next: bool
    has_prev: bool


class GetRecordByIdResponse(BaseModel):
    """Response model for getting record by ID."""

    record: ExistingMARCRecord
