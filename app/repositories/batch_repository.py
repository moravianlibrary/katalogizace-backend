from app.domain.enums.sort import TimestampSortField, SortOrder
from fastapi import Depends
from sqlalchemy import func, select, or_
from app.core.dependencies import get_db
from app.models.batch import Batch
from app.models.book import Book
from app.schemas.batch import BatchCreate, BatchUpdate
from typing import Optional
from app.models.user import BatchUserPermission, Permission

from app.domain.enums.batch import BatchState


class BatchRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def get_batch_by_id(self, batch_id: int) -> Batch | None:
        batch = await self.db.get(Batch, batch_id)
        return batch

    async def get_all_batches(self) -> list[Batch]:
        batches = (await self.db.execute(select(Batch))).scalars().all()
        return batches


    async def create_batch(
        self,
        batch: BatchCreate,
        created_by: str,
        state: BatchState,
        auto_commit: bool = True,
    ) -> Batch:
        new_batch = Batch(
            name=batch.name,
            description=batch.description,
            created_by=created_by,
            state=state.value,
        )
        self.db.add(new_batch)
        await self.db.flush()
        if auto_commit:
            await self.db.commit()
        await self.db.refresh(new_batch)
        return new_batch

    async def get_batches_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        email: Optional[str] = None,
        user_id: Optional[int] = None,
        is_admin: bool = False,
        search_query: str | None = None,
        batch_state: BatchState | None = None,
        sort_by: TimestampSortField = TimestampSortField.MODIFIED_AT,
        sort_order: SortOrder = SortOrder.DESC
    ) -> tuple[list[tuple[Batch, int]], int]:
        base_query = select(Batch.id, Batch.modified_at)


        sort_by_map = {
            TimestampSortField.CREATED_AT: { 
                SortOrder.DESC: Batch.created_at.desc,
                SortOrder.ASC: Batch.created_at.asc 
            },
            TimestampSortField.MODIFIED_AT: { 
                SortOrder.DESC: Batch.modified_at.desc,
                SortOrder.ASC: Batch.modified_at.asc 
            },
        }
        sort_by_func = sort_by_map[sort_by][sort_order]
        sort_by_id_map = { SortOrder.ASC: Batch.id.asc, SortOrder.DESC: Batch.id.desc }
        sort_by_id_func = sort_by_id_map[sort_order]

        if not is_admin:
            if user_id is None:
                return [], 0

            # user can see batches where they have at least read permission
            base_query = (
                select(Batch.id, Batch.created_at, Batch.modified_at)
                .join(
                    BatchUserPermission, BatchUserPermission.batch_id == Batch.id
                )
                .join(Permission, Permission.id == BatchUserPermission.permission_id)
                .where(BatchUserPermission.user_id == user_id)
                .where(Permission.name == "read")
                .distinct()
            )

        if email:
            base_query = base_query.where(Batch.created_by == email)
        if batch_state:
            base_query = base_query.where(Batch.state == batch_state)
        if search_query:
            base_query = base_query.where(
                or_(
                    Batch.name.icontains(search_query),
                    Batch.description.icontains(search_query),
                )
            )

        count_query = select(func.count()).select_from(base_query.subquery())
        total_count = (await self.db.execute(count_query)).scalar() or 0

        paged_batch_ids_subquery = (
            base_query.order_by(sort_by_func(), sort_by_id_func())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .subquery()
        )

        book_counts_subquery = (
            select(
                Book.batch_id.label("batch_id"),
                func.count(Book.id).label("num_books"),
            )
            .group_by(Book.batch_id)
            .subquery()
        )

        query = (
            select(Batch, func.coalesce(book_counts_subquery.c.num_books, 0))
            .join(paged_batch_ids_subquery, paged_batch_ids_subquery.c.id == Batch.id)
            .outerjoin(
                book_counts_subquery, book_counts_subquery.c.batch_id == Batch.id
            )
            .order_by(sort_by_func(), sort_by_id_func())
        )
        batches = (await self.db.execute(query)).all()
        return batches, total_count

    async def update_batch(
        self, batch_id: int, batch_update_data: BatchUpdate
    ) -> Optional[Batch]:
        existing_batch = await self.db.get(Batch, batch_id)
        if not existing_batch:
            return None

        if batch_update_data.name is not None:
            existing_batch.name = batch_update_data.name
        if batch_update_data.state is not None:
            existing_batch.state = batch_update_data.state.value

        existing_batch.description = batch_update_data.description

        await self.db.commit()
        await self.db.refresh(existing_batch)
        return existing_batch

    async def delete_batch(self, batch_id: int) -> bool:
        batch = await self.db.get(Batch, batch_id)
        if not batch:
            return False

        await self.db.delete(batch)
        await self.db.commit()
        return True
