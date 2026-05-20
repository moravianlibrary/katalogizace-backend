from fastapi import Depends
from sqlalchemy import delete, select

from app.core.dependencies import get_db
from app.models.warnings import BookWarning


class WarningRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def get_warnings_by_book_id(self, book_id: int) -> list[BookWarning]:
        result = await self.db.execute(
            select(BookWarning)
            .where(BookWarning.book_id == book_id)
            .order_by(BookWarning.id.asc())
        )
        return result.scalars().all()

    async def create_warning(self, book_id: int, warning: str) -> None:
        self.db.add(BookWarning(book_id=book_id, warning=warning))
        await self.db.commit()

    async def delete_warning(self, book_id: int, warning_id: int) -> None:
        await self.db.execute(
            delete(BookWarning).where(
                BookWarning.book_id == book_id, BookWarning.id == warning_id
            )
        )
        await self.db.commit()
