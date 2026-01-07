from pydantic import BaseModel
from app.schemas.schemas.batch import BatchState


class UpdateBatchRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    state: BatchState | None = None
