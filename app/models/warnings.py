from sqlalchemy.orm import Mapped, mapped_column
from app.core.database.base import Base
from app.models.book import Book
from sqlalchemy import String
from sqlalchemy import ForeignKey
from sqlalchemy.orm import relationship


class BookWarning(Base):
    __tablename__ = "book_warnings"
    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"))
    warning: Mapped[str] = mapped_column(String)
    book: Mapped["Book"] = relationship(back_populates="warnings")
