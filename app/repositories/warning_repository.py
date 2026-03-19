from fastapi import Depends
from app.core.dependencies import get_db
from app.models.warnings import BookWarning


class WarningRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def get_warnings_by_book_id(self, book_id: int):
        return self.db.query(BookWarning).filter(BookWarning.book_id == book_id).all()

    async def create_warning(self, book_id: int, warning: str):
        self.db.add(BookWarning(book_id=book_id, warning=warning))
        self.db.commit()

    async def delete_warning(self, book_id: int, warning_id: int):
        self.db.query(BookWarning).filter(
            BookWarning.book_id == book_id, BookWarning.id == warning_id
        ).delete()
        self.db.commit()
