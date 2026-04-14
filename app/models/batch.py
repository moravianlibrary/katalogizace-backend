from sqlalchemy.orm import Mapped, mapped_column
from app.core.database.base import Base
from datetime import datetime
from sqlalchemy import func, String, Text
from sqlalchemy import ForeignKey
from sqlalchemy import Enum as SqlEnum
from typing import Optional, TYPE_CHECKING
from sqlalchemy.orm import relationship
from enum import Enum

if TYPE_CHECKING:
    from .book import Book
    from .user import BatchUserPermission


def _batch_books_order_by():
    from .book import Book

    return (Book.created_at.desc(), Book.id.desc())


class BatchState(str, Enum):
    CREATED = "created"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class Batch(Base):
    __tablename__ = "batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    modified_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    state: Mapped[BatchState] = mapped_column(
        SqlEnum(BatchState, native_enum=False, length=50),
        default=BatchState.CREATED,
        server_default=BatchState.CREATED.value,
    )
    books: Mapped[list["Book"]] = relationship(
        back_populates="batch",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by=_batch_books_order_by,
    )
    created_by: Mapped[str] = mapped_column(
        String(255), ForeignKey("users.email", ondelete="SET NULL")
    )

    user_permission_links: Mapped[list["BatchUserPermission"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def book_ids(self) -> list[int]:
        return [book.id for book in self.books]
