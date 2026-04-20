from datetime import datetime

from pydantic import BaseModel, Field

from app.domain.enums.batch import BatchState
from app.domain.enums.user import UserPermission


class BatchNameDescription(BaseModel):
    name: str
    description: str | None = None


class BatchInfo(BaseModel):
    batch_id: int = Field(alias="id", serialization_alias="batch_id")
    name: str
    description: str | None = None
    created_by: str  # user email
    state: BatchState = BatchState.CREATED
    created_at: datetime
    modified_at: datetime
    num_books: int = 0


class BatchInfoWithPermissions(BatchInfo):
    permissions: list[UserPermission] = Field(default_factory=list)


class BatchInfoWithBooks(BatchInfo):
    book_ids: list[int] = Field(default_factory=list)


class BatchUpdate(BatchNameDescription):
    state: BatchState


class BatchCreate(BatchNameDescription):
    pass
