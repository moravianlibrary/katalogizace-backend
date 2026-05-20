from datetime import datetime

from pydantic import BaseModel, Field

from app.domain.enums.batch import BatchState
from app.domain.enums.user import UserPermission


class BatchInfo(BaseModel):
    batch_id: int = Field(alias="id", serialization_alias="batch_id")
    name: str
    description: str | None = None


class BatchDetail(BatchInfo):
    created_by: str  # user email
    state: BatchState = BatchState.CREATED
    created_at: datetime
    modified_at: datetime
    num_books: int = 0


class BatchDetailWithPermissions(BatchDetail):
    permissions: list[UserPermission] = Field(default_factory=list)


class BatchDetailWithBooks(BatchDetail):
    book_ids: list[int] = Field(default_factory=list)


class BatchCreate(BaseModel):
    name: str
    description: str | None = None


class BatchUpdate(BatchCreate):
    state: BatchState
