from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import ForeignKey, JSON

from app.core.database.base import Base
from app.models.book import Book


class Image(Base):
    __tablename__ = "book_images"
    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"))
    page_categories: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    book: Mapped["Book"] = relationship(back_populates="images")
