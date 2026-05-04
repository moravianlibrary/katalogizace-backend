from sqlalchemy.orm import Mapped, mapped_column
from app.core.database.base import Base
from datetime import datetime
from sqlalchemy import func, JSON, String, Text
from app.domain.enums.workflow import ProcessState, RecordState
from sqlalchemy import Enum as SqlEnum
from sqlalchemy import ForeignKey
from typing import Optional, TYPE_CHECKING
from sqlalchemy.orm import relationship

if TYPE_CHECKING:
    from .batch import Batch
    from .image import Image
    from .warnings import BookWarning


class Book(Base):
    __tablename__ = "books"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    modified_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )
    title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    author: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    year_of_publishing: Mapped[Optional[int]] = mapped_column(nullable=True)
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
    created_by: Mapped[str | None] = mapped_column(
        String(255), ForeignKey("users.email", ondelete="SET NULL"), nullable=True
    )
    images: Mapped[list["Image"]] = relationship(
        back_populates="book", cascade="all, delete-orphan", lazy="selectin"
    )
    warnings: Mapped[list["BookWarning"]] = relationship(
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
