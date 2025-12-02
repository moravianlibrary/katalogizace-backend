from pydantic import BaseModel, Field
from datetime import datetime
from typing import Any, Optional
import pytz
from shared.models.workflow.state import TaskState
from shared.models.workflow.provenance import Step
from shared.models.marc.records import ExistingMarcRecord
from shared.models.workflow.image import BookImage


class BookRecordInfo(BaseModel):
    book_id: str
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    modified_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    state: TaskState = Field(default=TaskState.CREATED)
    images: list[BookImage] = Field(default_factory=list)
    hatchet_workflow_id: str | None = None
    batch_id: str | None = None
    error_message: str | None = None


class BookRecord(BookRecordInfo):
    extracted_marc_record: dict[str, Any] | None = None
    library_sigla: Optional[str] = None
    images_bucket: str
    existing_marc_records: list[ExistingMarcRecord] = Field(default_factory=list)
    last_edited_record: Optional[ExistingMarcRecord] = None
    provenance: dict[str, list[Step]] = Field(default_factory=dict)
