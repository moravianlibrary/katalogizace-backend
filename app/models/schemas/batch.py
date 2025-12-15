from pydantic import BaseModel, Field
from datetime import datetime
import pytz


class Batch(BaseModel):
    batch_id: str
    name: str
    description: str | None = None
    book_ids: list[str] = Field(default_factory=list)
    created_by: str  # user email
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(pytz.timezone("CET"))
    )
