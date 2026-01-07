from sqlalchemy.orm import Mapped, mapped_column
from app.core.database.base import Base
from datetime import datetime
from sqlalchemy import func, JSON, String, Text
from app.schemas.workflow.state import ProcessState, RecordState
from sqlalchemy import Enum as SqlEnum
from app.schemas.workflow.image import PageType
from sqlalchemy import ForeignKey
from typing import Optional, TYPE_CHECKING
from sqlalchemy.orm import relationship

if TYPE_CHECKING:
    from .batch import Batch


class Book(Base):
    __tablename__ = "books"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )
    process_state: Mapped[ProcessState] = mapped_column(
        SqlEnum(ProcessState, native_enum=False, length=50),
        default=ProcessState.CREATED,
        server_default=ProcessState.CREATED.value,
    )
    record_state: Mapped[RecordState] = mapped_column(
        SqlEnum(RecordState, native_enum=False, length=50),
        default=RecordState.NEW,
        server_default=RecordState.NEW.value,
    )
    images: Mapped[list["BookImage"]] = relationship(
        back_populates="book", cascade="all, delete-orphan", lazy="selectin"
    )
    hatchet_workflow_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    extracted_MARC_record: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    last_edited_record: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    provenance: Mapped[Optional[dict]] = mapped_column(
        JSON, nullable=True, server_default="{}"
    )
    images_bucket: Mapped[str] = mapped_column(String(255), server_default="images")
    existing_MARC_records: Mapped[Optional[list]] = mapped_column(
        JSON, nullable=True, server_default="[]"
    )
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id", ondelete="CASCADE"))
    batch: Mapped["Batch"] = relationship(back_populates="books")


class BookImage(Base):
    __tablename__ = "book_images"
    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"))
    page_type: Mapped[Optional[PageType]] = mapped_column(
        SqlEnum(PageType, native_enum=False, length=50), nullable=True
    )
    sequence_number: Mapped[Optional[int]] = mapped_column(nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    book: Mapped["Book"] = relationship(back_populates="images")
