from fastapi import Depends
from sqlalchemy import func, select
from app.api.deps import get_db
from app.models.batch import Batch
from app.schemas.batch import BatchCreate, BatchState, BatchUpdate
from typing import Optional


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
        self, page: int = 1, page_size: int = 20, email: Optional[str] = None
    ) -> tuple[list[Batch], int]:
        query = select(Batch)
        if email:
            query = query.filter(Batch.created_by == email)

        count_query = select(func.count()).select_from(query.subquery())
        total_count_result = await self.db.execute(count_query)
        total_count = total_count_result.scalar()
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
        if batch_update_data.description is not None:
            existing_batch.description = batch_update_data.description
        if batch_update_data.state is not None:
            existing_batch.state = batch_update_data.state.value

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
