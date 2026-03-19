from sqlalchemy.orm import Mapped, mapped_column
from app.core.database.base import Base
from app.models.book import Book
from sqlalchemy import Enum as SqlEnum
from app.schemas.workflow.image import PageType
from sqlalchemy import ForeignKey
from typing import Optional
from sqlalchemy.orm import relationship


class Image(Base):
    __tablename__ = "book_images"
    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"))
    page_type: Mapped[Optional[PageType]] = mapped_column(
        SqlEnum(PageType, native_enum=False, length=50), nullable=True
    )
    book: Mapped["Book"] = relationship(back_populates="images")
