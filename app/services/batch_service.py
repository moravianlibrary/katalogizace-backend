from app.domain.enums.sort import TimestampSortField, SortOrder
from fastapi import Depends
from app.core.dependencies import get_s3_client
from app.object_storage.S3Client import S3Client
from app.repositories.batch_membership_repository import BatchMembershipRepository
from app.repositories.batch_repository import BatchRepository
from app.schemas.batch import (
    BatchCreate,
    BatchDetail,
    BatchDetailWithPermissions,
    BatchDetailWithBooks,
    BatchUpdate, BatchInfo,
)
from typing import Annotated
from app.exceptions import BatchCreationError, BatchNotFoundError
from app.schemas.user.user import (
    BatchPermissionRequest,
    UserBatchPermissions,
)
from app.repositories.user_repository import UserRepository
from app.domain.enums.batch import BatchState
from app.domain.enums.user import UserPermission, UserRole

DEFAULT_BATCH_PERMISSIONS = [
    UserPermission.READ,
    UserPermission.WRITE,
    UserPermission.DELETE,
    UserPermission.EDIT,
    UserPermission.EXPORT,
]


class BatchService:
    def __init__(
        self,
        batch_repository: Annotated[BatchRepository, Depends(BatchRepository)],
        s3_storage_client: Annotated[S3Client, Depends(get_s3_client)],
        user_repository: Annotated[UserRepository, Depends(UserRepository)],
        batch_membership_repository: Annotated[
            BatchMembershipRepository, Depends(BatchMembershipRepository)
        ],
    ):
        self.batch_repository = batch_repository
        self.s3_storage_client = s3_storage_client
        self.user_repository = user_repository
        self.batch_membership_repository = batch_membership_repository

    async def create_batch(self, batch_data: BatchCreate, created_by: str, creator_id: int) -> BatchDetail:
        try:
            new_batch = await self.batch_repository.create_batch(
                batch=batch_data,
                created_by=created_by,
                state=BatchState.CREATED,
                auto_commit=False,
            )
            if not new_batch:
                raise BatchCreationError("Database insertion failed")

            new_batch_info = BatchDetail.model_validate(new_batch, from_attributes=True)

            success = await self.batch_membership_repository.set_user_batch_permissions(
                creator_id,
                new_batch_info.batch_id,
                DEFAULT_BATCH_PERMISSIONS,
                auto_commit=False,
            )
            if not success:
                raise BatchCreationError(
                    "Failed to assign default permissions to batch creator"
                )

            await self.batch_repository.db.commit()
            return new_batch_info
        except Exception:
            await self.batch_repository.db.rollback()
            raise

    async def get_all_batches_info(self) -> list[BatchInfo]:
        batches_db = await self.batch_repository.get_all_batches()
        batch_infos = [BatchInfo.model_validate(batch, from_attributes=True) for batch in batches_db]
        return batch_infos

    async def get_batch_by_id(self, batch_id: int) -> BatchDetailWithBooks:
        batch = await self.batch_repository.get_batch_by_id(batch_id)
        if batch is None:
            raise BatchNotFoundError(batch_id)
        batch_info = BatchDetailWithBooks.model_validate(batch, from_attributes=True)
        batch_info.num_books = len(batch_info.book_ids)
        return batch_info

    async def get_batches_paginated(
        self,
        user_id: int,
        page: int = 1,
        page_size: int = 20,
        email: str | None = None,
        role: UserRole | None = None,
        search_query: str | None = None,
        batch_state: BatchState | None = None,
        sort_by: TimestampSortField = TimestampSortField.MODIFIED_AT,
        sort_order: SortOrder = SortOrder.DESC
    ) -> tuple[list[BatchDetailWithPermissions], int, bool, bool]:

        is_admin = role == UserRole.ADMIN
        batches, total_count = await self.batch_repository.get_batches_paginated(
            page=page,
            page_size=page_size,
            email=email,
            user_id=user_id,
            is_admin=is_admin,
            search_query=search_query,
            batch_state=batch_state,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        user_batches_permissions_map = (
            await self.batch_membership_repository.get_user_batches_permissions(
                user_id, batch_ids=[batch.id for batch, _ in batches]
            )
        )

        batch_infos: list[BatchDetailWithPermissions] = []
        for batch, num_books in batches:
            batch_info_with_permissions = BatchDetailWithPermissions.model_validate(
                batch, from_attributes=True
            )
            batch_info_with_permissions.num_books = int(num_books)
            batch_info_with_permissions.permissions = user_batches_permissions_map.get(
                batch.id, []
            )
            batch_infos.append(batch_info_with_permissions)

        has_next = (page * page_size) < total_count
        has_prev = page > 1
        return (batch_infos, total_count, has_next, has_prev)

    async def update_batch(
        self, batch_id: int, batch_update_data: BatchUpdate
    ) -> BatchDetail | None:
        updated_batch = await self.batch_repository.update_batch(
            batch_id, batch_update_data
        )
        if not updated_batch:
            raise BatchNotFoundError(batch_id)
        return BatchDetail.model_validate(updated_batch, from_attributes=True)

    async def delete_batch(
        self,
        batch_id: int,
    ) -> bool:
        existing_batch = await self.batch_repository.get_batch_by_id(batch_id)

        if not existing_batch:
            raise BatchNotFoundError(batch_id)
        batch_with_books = BatchDetailWithBooks.model_validate(
            existing_batch, from_attributes=True
        )

        batch_book_ids = batch_with_books.book_ids
        deleted = await self.batch_repository.delete_batch(batch_id)

        if deleted:
            for book_id in batch_book_ids:
                self.s3_storage_client.delete_book_images(book_id)

        return deleted

    async def bulk_add_batch_members(
        self, batch_id: int, permission_requests: list[BatchPermissionRequest]
    ) -> int:
        batch = await self.batch_repository.get_batch_by_id(batch_id)
        if not batch:
            raise BatchNotFoundError(batch_id)
        num_inserted = await self.batch_membership_repository.bulk_add_membership(
            batch, permission_requests
        )
        return num_inserted

    async def bulk_update_batch_members(
        self, batch_id: int, permission_requests: list[BatchPermissionRequest]
    ) -> int:
        batch = await self.batch_repository.get_batch_by_id(batch_id)
        if not batch:
            raise BatchNotFoundError(batch_id)
        num_updated = await self.batch_membership_repository.bulk_update_membership(
            batch, permission_requests
        )
        return num_updated

    async def bulk_delete_batch_members(
        self, batch_id: int, user_ids: list[int]
    ) -> int:
        batch = await self.batch_repository.get_batch_by_id(batch_id)
        if not batch:
            raise BatchNotFoundError(batch_id)
        num_deleted = await self.batch_membership_repository.bulk_delete_membership(
            batch, user_ids
        )
        return num_deleted

    async def get_batch_members(self, batch_id: int) -> list[UserBatchPermissions]:
        batch = await self.batch_repository.get_batch_by_id(batch_id)
        if not batch:
            raise BatchNotFoundError(batch_id)
        return await self.batch_membership_repository.get_batch_permissions(batch)
