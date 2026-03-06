from fastapi import Depends
from sqlalchemy import func, select
from app.core.dependencies import get_db
from app.models.batch import Batch
from app.schemas.batch import BatchCreate, BatchState, BatchUpdate
from typing import Optional
from app.models.user import BatchUserPermission, Permission


class BatchRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def get_batch_by_id(self, batch_id: int) -> Optional[Batch]:
        batch = await self.db.get(Batch, batch_id)
        return batch

    async def create_batch(
        self, batch: BatchCreate, created_by: str, state: BatchState
    ) -> Batch:
        new_batch = Batch(
            name=batch.name,
            description=batch.description,
            created_by=created_by,
            state=state.value,
        )
        self.db.add(new_batch)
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
    ) -> tuple[list[Batch], int]:
        query = select(Batch)

        if not is_admin:
            if user_id is None:
                return [], 0

            # user can see batches where they have at least read permission
            query = (
                query.join(
                    BatchUserPermission, BatchUserPermission.batch_id == Batch.id
                )
                .join(Permission, Permission.id == BatchUserPermission.permission_id)
                .where(BatchUserPermission.user_id == user_id)
                .where(Permission.name == "read")
                .distinct()
            )

        if email:
            query = query.where(Batch.created_by == email)

        count_query = select(func.count()).select_from(query.subquery())
        total_count = (await self.db.execute(count_query)).scalar() or 0

        query = (
            query.order_by(Batch.modified_at.desc(), Batch.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        batches = (await self.db.execute(query)).scalars().all()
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
