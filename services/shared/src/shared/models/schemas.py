from enum import Enum
from datetime import datetime
from pydantic import BaseModel, Field
from typing import Any


class TaskState(str, Enum):
    NEW = "new"
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    READY = "ready"
    FAILED = "failed"
    COMPLETED = "completed"


class BookRecordInfo(BaseModel):
    book_id: str
    created_at: datetime = Field(default_factory=datetime.now)
    modified_at: datetime = Field(default_factory=datetime.now)
    state: TaskState = Field(default=TaskState.NEW)
    image_ids: list[str] = Field(default_factory=list)
    hatchet_workflow_id: str | None = None
    batch_id: str | None = None
    error_message: str | None = None


class BookRecord(BookRecordInfo):
    marc_record: dict[str, Any] | None = None
