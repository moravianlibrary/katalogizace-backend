from pydantic import BaseModel
from app.models.schemas.batch import BatchState


class UpdateBatchRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    state: BatchState | None = None
