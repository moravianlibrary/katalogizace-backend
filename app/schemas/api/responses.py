from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
from app.schemas.book import BookRecord, BookRecordInfo
from app.schemas.MARC.records import ExistingMARCRecord
from app.domain.enums.workflow import ProcessState, RecordState
from app.schemas.workflow.provenance import Step
from app.schemas.workflow.image import BookImage
from typing import Annotated
from app.schemas.batch import BatchDetailWithPermissions

from typing import Dict, Literal
from pydantic import HttpUrl

########## BOOK RESPONSES #########

class PresignedPostUploadResponse(BaseModel):
    method: Literal["POST"] = "POST"
    upload_url: HttpUrl
    fields: Dict[str, str] = Field(
        description="Form fields that must be sent unchanged in multipart/form-data"
    )
    image_id: int
    object_key: str
    expires_in_seconds: int
    max_upload_bytes: int

class BookStatusResponse(BookRecordInfo):
    """Response model for book status queries."""

    ...


class BookCreateResponse(BaseModel):
    """Response model for book creation."""

    book_id: int
    process_state: ProcessState
    record_state: RecordState
    batch_id: Optional[int] = None
    created_at: datetime


class BookImageUploadResponse(BaseModel):
    """Response model for book image upload."""

    book_id: int
    image_id: int


class BookImageDeleteResponse(BookImageUploadResponse):
    """Response model for book image deletion."""

    deleted: bool


class BookResultResponse(BookRecord):
    """Response model for book result queries."""

    batch_name: str | None = None

    # # Exclude this field from response
    images_bucket: Annotated[str, Field(exclude=True)]


class BookUploadResponse(BaseModel):
    """Response model for image upload."""

    book_id: int
    process_state: ProcessState
    record_state: RecordState
    hatchet_workflow_id: str | None = None
    batch_id: int | None = None
    images: list[BookImage] = Field(default_factory=list)
    created_at: datetime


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
    book_id: int | None = None


class CandidateProvenanceResponse(BaseModel):
    """Response model for candidate provenance."""

    book_id: int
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


class BookImageUrlResponse(BaseModel):
    url: str
    expiration_seconds: int

######### BATCH RESPONSES #########


class PaginatedBatchesResponse(BaseModel):
    """Response model for returning multiple batches."""

    batches: list[BatchDetailWithPermissions] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    has_next: bool
    has_prev: bool


class BatchBooksResponse(BaseModel):
    """Response model for batch queries."""

    id: int
    books: list[BookStatusResponse]
    total_count: int
    state_counts: dict[str, int] = Field(default_factory=dict)


class BatchPermissionAddResponse(BaseModel):
    """Response model for adding members to batches"""

    num_permissions_added: int


class BatchPermissionUpdateResponse(BaseModel):
    """Response model for updating members in batches"""

    num_permissions_updated: int


class BatchPermissionDeleteResponse(BaseModel):
    """Response model for deleting members from batches"""

    num_permissions_deleted: int


