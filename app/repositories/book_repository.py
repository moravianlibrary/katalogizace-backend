from fastapi import Depends
from app.api.deps import get_db
from app.models.book import Book
from sqlalchemy import select
from typing import Optional
from app.schemas.workflow.state import ProcessState, RecordState
from app.schemas.workflow.provenance import Step
from app.schemas.MARC.records import ExistingMARCRecord


class BookRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def get_book_by_id(self, book_id: int) -> Book | None:
        book = await self.db.get(Book, book_id)
        return book

    async def get_book_by_batch(self, batch_id: int) -> list[Book]:
        result = await self.db.execute(select(Book).where(Book.batch_id == batch_id))
        return result.scalars().all()

    async def get_books_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        process_state: Optional[ProcessState] = None,
        record_state: Optional[RecordState] = None,
        batch_id: Optional[int] = None,
    ) -> tuple[list[Book], int]:
        query = select(Book)

        if process_state:
            query = query.where(Book.process_state == process_state.value)
        if record_state:
            query = query.where(Book.record_state == record_state.value)
        if batch_id:
            query = query.where(Book.batch_id == batch_id)

        total_count_result = await self.db.execute(query)
        total_count = total_count_result.scalars().count()

        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        books = result.scalars().all()

        return books, total_count

    async def update_book_process_state(
        self, book_id: int, new_state: ProcessState
    ) -> Optional[Book]:
        book = await self.db.get(Book, book_id)
        if not book:
            return None

        book.process_state = new_state.value
        await self.db.commit()
        await self.db.refresh(book)
        return book

    async def update_book_record_state(
        self, book_id: int, new_state: RecordState
    ) -> Optional[Book]:
        book = await self.db.get(Book, book_id)
        if not book:
            return None

        book.record_state = new_state.value
        await self.db.commit()
        await self.db.refresh(book)
        return book

    async def update_book_error_message(
        self, book_id: int, error_message: Optional[str]
    ) -> Optional[Book]:
        book = await self.db.get(Book, book_id)
        if not book:
            return None

        book.error_message = error_message
        await self.db.commit()
        await self.db.refresh(book)
        return book

    async def update_book_extracted_record(
        self,
        book_id: int,
        extracted_MARC_record: dict,
        process_state: ProcessState = ProcessState.COMPLETED,
    ) -> bool:
        book = await self.db.get(Book, book_id)
        if not book:
            return False

        book.extracted_MARC_record = extracted_MARC_record
        book.process_state = process_state.value
        await self.db.commit()
        await self.db.refresh(book)
        return True

    async def update_book_revision(self, book_id: int, revised_record: dict):
        book = await self.db.get(Book, book_id)
        if not book:
            return False

        book.revised_record = revised_record
        await self.db.commit()
        await self.db.refresh(book)
        return True

    async def update_book_provenance(
        self, book_id: int, provenance: dict[str, list[Step]]
    ) -> Optional[Book]:
        book = await self.db.get(Book, book_id)
        if not book:
            return None

        book.provenance = provenance
        await self.db.commit()
        await self.db.refresh(book)
        return book

    async def update_book_existing_records(
        self, book_id: int, existing_records: list[ExistingMARCRecord]
    ) -> Optional[Book]:
        book = await self.db.get(Book, book_id)
        if not book:
            return None

        book.existing_records = existing_records
        await self.db.commit()
        await self.db.refresh(book)
        return book
