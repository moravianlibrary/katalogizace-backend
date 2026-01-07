from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from typing import Any, Optional
import pytz
from app.schemas.workflow.state import ProcessState, RecordState
from app.schemas.workflow.provenance import Step
from app.schemas.MARC.records import ExistingMARCRecord
from app.schemas.workflow.image import BookImage


class BookRecordInfo(BaseModel):
    book_id: str
    batch_id: str
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    modified_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    process_state: ProcessState = Field(default=ProcessState.CREATED)
    record_state: RecordState = Field(default=RecordState.NEW)
    images: list[BookImage] = Field(default_factory=list)
    hatchet_workflow_id: str | None = None
    error_message: str | None = None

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


class BookRecord(BookRecordInfo):
    extracted_MARC_record: dict[str, Any] | None = None
    images_bucket: str
    existing_MARC_records: list[ExistingMARCRecord] = Field(default_factory=list)
    last_edited_record: Optional[ExistingMARCRecord] = None
    provenance: dict[str, list[Step]] = Field(default_factory=dict)
