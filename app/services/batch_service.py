from fastapi import Depends
from app.api.deps import get_minio_client
from app.minio_storage.MinIOClient import MinIOClient
from app.repositories.batch_repository import BatchRepository
from app.schemas.batch import (
    BatchCreate,
    BatchState,
    BatchInfo,
    BatchInfoWithBooks,
    BatchUpdate,
)
from typing import Annotated


class BatchService:
    def __init__(
        self,
        batch_repository: Annotated[BatchRepository, Depends(BatchRepository)],
        minio_storage_client: Annotated[MinIOClient, Depends(get_minio_client)],
    ):
        self.batch_repository = batch_repository
        self.minio_storage_client = minio_storage_client

    async def create_batch(self, batch_data: BatchCreate, created_by: str) -> BatchInfo:
        new_batch = await self.batch_repository.create_batch(
            batch=batch_data, created_by=created_by, state=BatchState.CREATED
        )
        new_batch_info = BatchInfo.model_validate(new_batch, from_attributes=True)
        return new_batch_info

    async def get_batch_by_id(self, batch_id: int) -> BatchInfoWithBooks | None:
        batch = await self.batch_repository.get_batch_by_id(batch_id)
        if not batch:
            return None
        return BatchInfoWithBooks.model_validate(batch, from_attributes=True)

    async def get_batches_paginated(
        self, page: int = 1, page_size: int = 20, email: str | None = None
    ) -> tuple[list[BatchInfoWithBooks], int]:
        batches, total_count = await self.batch_repository.get_batches_paginated(
            page=page, page_size=page_size, email=email
        )
        batch_infos = [
            BatchInfoWithBooks.model_validate(batch, from_attributes=True)
            for batch in batches
        ]
        return batch_infos, total_count

    async def update_batch(
        self, batch_id: int, batch_update_data: BatchUpdate
    ) -> BatchInfo | None:
        updated_batch = await self.batch_repository.update_batch(
            batch_id, batch_update_data
        )
        if not updated_batch:
            return None
        return BatchInfo.model_validate(updated_batch, from_attributes=True)

    async def delete_batch(
        self,
        batch_id: int,
    ) -> bool:
        existing_batch = await self.batch_repository.get_batch_by_id(batch_id)
        batch_with_books = (
            BatchInfoWithBooks.model_validate(existing_batch, from_attributes=True)
            if existing_batch
            else None
        )
        if not existing_batch or not batch_with_books:
            return False

        batch_book_ids = batch_with_books.book_ids
        deleted = await self.batch_repository.delete_batch(batch_id)

        if deleted:
            for book_id in batch_book_ids:
                self.minio_storage_client.delete_book_images(book_id)

        return deleted
