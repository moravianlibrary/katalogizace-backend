from enum import Enum
from datetime import datetime
from pydantic import BaseModel, Field


class TaskState(str, Enum):
    new = "new"
    scheduled = "scheduled"
    in_progress = "in_progress"
    ready = "ready"
    failed = "failed"
    completed = "completed"


class BookRecord(BaseModel):
    id: str 
    created_at: datetime = Field(default_factory=datetime.now)
    modified_at: datetime = Field(default_factory=datetime.now) 
    state: TaskState = Field(default=TaskState.new)
    image_ids: list[str] = Field(default_factory=list)
    hatchet_workflow_id: str | None = None