from enum import Enum
from pydantic import BaseModel, Field, field_validator
from datetime import datetime
import pytz


class BatchState(Enum):
    CREATED = "created"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class Batch(BaseModel):
    batch_id: str
    name: str
    description: str | None = None
    state: BatchState = BatchState.CREATED
    book_ids: list[str] = Field(default_factory=list)
    created_by: str  # user email
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
    modified_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )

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
