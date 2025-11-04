from enum import Enum
from datetime import datetime
from pydantic import BaseModel, Field
from typing import Any, Optional
import pytz
from shared.models.catalogues.quality import QualityScore
from shared.models.pipelineModels import MarcSubfield
from shared.models.pipelineModels import Step


class TaskState(str, Enum):
    NEW = "new"
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    READY = "ready"
    FAILED = "failed"
    COMPLETED = "completed"


class ExistingMarcRecordNormalField(BaseModel):
    tag: str
    ind1: str
    ind2: str
    subfields: list[MarcSubfield] = Field(default_factory=list)


class ExistingMarcRecordSpecialField(BaseModel):
    tag: str
    value: str


class ExistingMarcRecord(BaseModel):
    record_id: str
    leader: str
    quality_assessment: Optional[QualityScore] = None
    special_fields: list[ExistingMarcRecordSpecialField] = Field(default_factory=list)
    normal_fields: list[ExistingMarcRecordNormalField] = Field(default_factory=list)


class BookRecordInfo(BaseModel):
    book_id: str
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    modified_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    state: TaskState = Field(default=TaskState.NEW)
    image_ids: list[str] = Field(default_factory=list)
    hatchet_workflow_id: str | None = None
    batch_id: str | None = None
    error_message: str | None = None


class BookRecord(BookRecordInfo):
    extracted_marc_record: dict[str, Any] | None = None
    existing_marc_records: list[ExistingMarcRecord] = Field(default_factory=list)
    provenance: dict[str, list[Step]] = Field(default_factory=dict)
