from app.domain.enums.sort import TimestampSortField, SortOrder
from fastapi import Depends
from app.core.dependencies import get_db
from app.models.book import Book
from app.models.batch import Batch
from sqlalchemy import select, func, or_
from typing import Any, Optional
from app.domain.enums.workflow import ProcessState, RecordState
from app.schemas.MARC.records import ExistingMARCRecord


class BookRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def create_book(
        self,
        batch_id: int,
        created_by: str | None = None,
        images_bucket: str = "images",
        auto_commit: bool = True,
    ) -> Book:
        new_book = Book(
            batch_id=batch_id,
            process_state=ProcessState.CREATED.value,
            record_state=RecordState.NEW.value,
            images_bucket=images_bucket,
            created_by=created_by,
        )
        self.db.add(new_book)
        await self.db.flush()
        if auto_commit:
            await self.db.commit()
        await self.db.refresh(new_book)
        return new_book

    async def get_book_by_id(self, book_id: int) -> Book | None:
        book = await self.db.get(Book, book_id)
        return book

    async def get_batch_id_for_book(self, book_id: int) -> int | None:
        result = await self.db.execute(
            select(Book.batch_id).where(Book.id == book_id).limit(1)
        )
        return result.scalar_one_or_none()

    async def get_book_by_batch(self, batch_id: int) -> list[Book]:
        result = await self.db.execute(select(Book).where(Book.batch_id == batch_id))
        return result.scalars().all()

    async def get_batch_name_for_book(self, book_id: int) -> str | None:
        query = (
            select(Batch.name)
            .join(Book, Book.batch_id == Batch.id)
            .where(Book.id == book_id)
        )
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_books_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        process_state: ProcessState | None = None,
        record_state: RecordState | None = None,
        batch_id: int | None = None,
        search_query: str | None = None,
        sort_by: TimestampSortField = TimestampSortField.CREATED_AT,
        sort_order: SortOrder = SortOrder.DESC
    ) -> tuple[list[Book], int]:

        sort_by_map = {
            TimestampSortField.CREATED_AT: { 
                SortOrder.DESC: Book.created_at.desc,
                SortOrder.ASC: Book.created_at.asc 
            },
            TimestampSortField.MODIFIED_AT: { 
                SortOrder.DESC: Book.modified_at.desc,
                SortOrder.ASC: Book.modified_at.asc 
            },
        }
        sort_by_func = sort_by_map[sort_by][sort_order]
        sort_by_id_map = { SortOrder.ASC: Book.id.asc, SortOrder.DESC: Book.id.desc }
        sort_by_id_func = sort_by_id_map[sort_order]

        query = select(Book)

        if process_state is not None:
            query = query.where(Book.process_state == process_state.value)
        if record_state is not None:
            query = query.where(Book.record_state == record_state.value)
        if batch_id is not None:
            query = query.where(Book.batch_id == batch_id)
        if search_query is not None:
            query = query.where(
                or_(
                    Book.author.icontains(search_query),
                    Book.title.icontains(search_query)
                )
            )

        count_query = select(func.count()).select_from(query.subquery())
        total_count_result = await self.db.execute(count_query)
        total_count = total_count_result.scalar()
        query = (
            query.order_by(sort_by_func(), sort_by_id_func())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        result = await self.db.execute(query)
        books = result.scalars().all()

        return books, total_count

    async def update_book_process_state(
        self, book_id: int, new_state: ProcessState, error_message: Optional[str] = None
    ) -> Optional[Book]:
        book = await self.db.get(Book, book_id)
        if not book:
            return None

        book.process_state = new_state.value
        book.error_message = error_message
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

    async def update_book_revision(
        self, book_id: int, revised_record: dict | None
    ) -> bool:
        book = await self.db.get(Book, book_id)
        if not book:
            return False

        book.last_edited_record = revised_record
        if revised_record is not None:
            book.record_state = RecordState.EDITED.value
        else:
            book.record_state = RecordState.NEW.value
        await self.db.commit()
        await self.db.refresh(book)
        return True

    async def update_book_extracted_metadata(
        self,
        book_id: int,
        title: Optional[str],
        author: Optional[str],
        year_of_publishing: Optional[int],
    ) -> Optional[Book]:
        book = await self.db.get(Book, book_id)
        if not book:
            return None

        book.title = title
        book.author = author
        book.year_of_publishing = year_of_publishing
        await self.db.commit()
        await self.db.refresh(book)
        return book

    async def update_hatchet_workflow_id(
        self, book_id: int, hatchet_workflow_id: str, new_state: ProcessState
    ) -> Optional[Book]:
        book = await self.db.get(Book, book_id)
        if not book:
            return None

        book.hatchet_workflow_id = hatchet_workflow_id
        book.process_state = new_state.value
        await self.db.commit()
        await self.db.refresh(book)
        return book

    async def update_book_provenance(
        self, book_id: int, provenance: dict[str, list[dict[str, Any]]]
    ) -> bool:
        book = await self.db.get(Book, book_id)
        if not book:
            return False

        book.provenance = provenance
        await self.db.commit()
        await self.db.refresh(book)
        return True



    async def update_book_existing_records(
        self,
        book_id: int,
        existing_records: list[ExistingMARCRecord],
        append_records: bool = False,
    ) -> bool:
        book = await self.db.get(Book, book_id)
        if not book:
            return False

        serialized_records = [record.model_dump() for record in existing_records]
        if append_records:
            current_records = list(book.existing_MARC_records or [])
            book.existing_MARC_records = current_records + serialized_records
        else:
            book.existing_MARC_records = serialized_records
        await self.db.commit()
        await self.db.refresh(book)
        return True

    async def delete_book(self, book_id: int) -> bool:
        book = await self.db.get(Book, book_id)
        if not book:
            return False

        await self.db.delete(book)
        await self.db.commit()
        return True
