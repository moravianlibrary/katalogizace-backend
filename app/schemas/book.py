from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from typing import Any, Optional, TYPE_CHECKING
import pytz
from app.domain.enums.workflow import ProcessState, RecordState
from app.schemas.workflow.provenance import Step
from app.schemas.MARC.records import ExistingMARCRecord
from app.schemas.workflow.image import BookImage

if TYPE_CHECKING:
    from app.models.book import Book as BookModel


class BookRecordInfo(BaseModel):
    book_id: int
    batch_id: int
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    modified_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    title: Optional[str] = None
    author: Optional[str] = None
    year_of_publishing: Optional[int] = None
    process_state: ProcessState = Field(default=ProcessState.CREATED)
    record_state: RecordState = Field(default=RecordState.NEW)
    images: list[BookImage] = Field(default_factory=list)
    hatchet_workflow_id: str | None = None
    error_message: str | None = None
    created_by: str | None = None

    @field_validator(
        "created_at", "modified_at", mode="before"
    )  # mongo saves datetime as UTC -> convert to CET
    @classmethod
    def convert_to_cet(cls, v):
        if isinstance(v, datetime):
            if v.tzinfo is None:
                v = v.replace(tzinfo=pytz.UTC)
            return v.astimezone(pytz.timezone("CET"))
        return v

    @classmethod
    def from_orm_model(cls, book: "BookModel") -> "BookRecordInfo":
        images = [
            BookImage(
                image_id=img.id,
                page_categories=img.page_categories,
            )
            for img in (book.images or [])
        ]

        return cls(
            book_id=book.id,
            batch_id=book.batch_id,
            created_at=book.created_at,
            modified_at=book.modified_at,
            process_state=book.process_state,
            title=book.title,
            created_by=book.created_by,
            author=book.author,
            year_of_publishing=book.year_of_publishing,
            record_state=book.record_state,
            images=images,
            hatchet_workflow_id=book.hatchet_workflow_id,
            error_message=book.error_message,
        )


class BookRecord(BookRecordInfo):
    extracted_MARC_record: dict[str, Any] | None = None
    images_bucket: str
    existing_MARC_records: list[ExistingMARCRecord] = Field(default_factory=list)
    last_edited_record: Optional[ExistingMARCRecord] = None
    provenance: dict[str, list[Step]] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_orm_model(cls, book: "BookModel") -> "BookRecord":
        images = [
            BookImage(
                image_id=img.id,
                page_categories=img.page_categories,
            )
            for img in (book.images or [])
        ]

        existing_records = [
            ExistingMARCRecord.model_validate(record)
            for record in (book.existing_MARC_records or [])
        ]

        last_edited = None
        if book.last_edited_record:
            last_edited = ExistingMARCRecord.model_validate(book.last_edited_record)

        provenance_dict = {}
        if book.provenance:
            for candidate_id, steps_data in book.provenance.items():
                provenance_dict[candidate_id] = [
                    Step.model_validate(step) for step in steps_data
                ]

        warnings = [warning.warning for warning in (book.warnings or [])]
        return cls(
            book_id=book.id,
            batch_id=book.batch_id,
            created_at=book.created_at,
            modified_at=book.modified_at,
            process_state=book.process_state,
            record_state=book.record_state,
            images=images,
            warnings=warnings,
            title=book.title,
            created_by=book.created_by,
            author=book.author,
            year_of_publishing=book.year_of_publishing,
            hatchet_workflow_id=book.hatchet_workflow_id,
            error_message=book.error_message,
            extracted_MARC_record=book.extracted_MARC_record,
            images_bucket=book.images_bucket,
            existing_MARC_records=existing_records,
            last_edited_record=last_edited,
            provenance=provenance_dict,
        )
