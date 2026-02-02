from fastapi import Depends
from app.api.deps import get_minio_client
from app.minio_storage.MinIOClient import MinIOClient
from typing import Annotated, Optional
from app.schemas.MARC.records import ExistingMARCRecord
from app.schemas.book import BookRecord, BookRecordInfo
from app.repositories.book_repository import BookRepository
from app.schemas.workflow.provenance import Step
from app.schemas.workflow.state import ProcessState, RecordState
import os


class BookService:
    def __init__(
        self,
        book_repository: Annotated[BookRepository, Depends(BookRepository)],
        minio_storage_client: Annotated[MinIOClient, Depends(get_minio_client)],
    ):
        self.book_repository = book_repository
        self.minio_storage_client = minio_storage_client

    async def get_books_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        process_state: Optional[ProcessState] = None,
        record_state: Optional[RecordState] = None,
        batch_id: int | None = None,
    ) -> tuple[list[BookRecordInfo], int, bool, bool]:
        books, total_count = await self.book_repository.get_books_paginated(
            page,
            page_size,
            batch_id=batch_id,
            process_state=process_state,
            record_state=record_state,
        )

        has_next = page * page_size < total_count
        has_prev = page > 1

        return (
            [BookRecordInfo.from_orm_model(book) for book in books],
            total_count,
            has_next,
            has_prev,
        )

    async def get_book_by_id(self, book_id: int) -> Optional[BookRecord]:
        book = await self.book_repository.get_book_by_id(book_id)
        if not book:
            return None
        return BookRecord.from_orm_model(book)

    async def update_book_process_state(
        self, book_id: int, new_state: ProcessState, error_message: Optional[str] = None
    ) -> Optional[BookRecord]:
        updated_book = await self.book_repository.update_book_process_state(
            book_id, new_state, error_message
        )
        if not updated_book:
            return None
        return BookRecord.from_orm_model(updated_book)

    async def update_book_extracted_record(
        self, book_id: int, extracted_MARC_record: dict
    ) -> bool:
        was_updated = await self.book_repository.update_book_extracted_record(
            book_id, extracted_MARC_record
        )
        return was_updated

    async def update_book_revision(self, book_id: int, revised_record: dict) -> bool:
        was_updated = await self.book_repository.update_book_revision(
            book_id, revised_record
        )
        return was_updated

    async def update_book_provenance(
        self, book_id: int, provenance_steps: dict[str, list[Step]]
    ) -> bool:
        was_updated = await self.book_repository.update_book_provenance(
            book_id, provenance_steps
        )
        return was_updated

    async def update_hatchet_workflow_id(
        self, book_id: int, hatchet_workflow_id: str, new_state: ProcessState
    ) -> Optional[BookRecord]:
        updated_book = await self.book_repository.update_hatchet_workflow_id(
            book_id, hatchet_workflow_id, new_state
        )
        if not updated_book:
            return None
        return BookRecord.from_orm_model(updated_book)

    async def update_existing_records(
        self, book_id: int, existing_records: list[ExistingMARCRecord]
    ) -> bool:
        was_updated = await self.book_repository.update_book_existing_records(
            book_id, existing_records
        )
        return was_updated

    async def create_book(self, batch_id: int) -> BookRecordInfo:
        book_images_bucket = os.getenv("MINIO_IMAGES_BUCKET", "images")
        new_book = await self.book_repository.create_book(batch_id, book_images_bucket)

        if new_book is None:
            raise Exception("Failed to create new book record.")

        return BookRecord.from_orm_model(new_book)

    async def delete_book(self, book_id: int) -> bool:
        book = await self.book_repository.get_book_by_id(book_id)
        if not book:
            return False

        deleted = await self.book_repository.delete_book(book_id)
        if deleted:
            self.minio_storage_client.delete_book_images(book_id)

        return deleted
