import pytest
from datetime import datetime, timezone
from app.domain.enums.batch import BatchState
from app.domain.enums.sort import SortOrder, TimestampSortField
from app.models.batch import Batch
from app.models.book import Book
from app.schemas.batch import BatchCreate, BatchUpdate
from tests.test_db import AsyncSessionAdapter, TestingSessionLocal, reset_database
from typing import Generator, Any
from app.repositories.batch_repository import BatchRepository


@pytest.fixture
def batch_repository() -> Generator[BatchRepository, Any, Any]:
    reset_database()
    session = TestingSessionLocal()
    adapter = AsyncSessionAdapter(session)
    repo = BatchRepository(db=adapter)

    try:
        yield repo
    finally:
        session.close()


async def create_batch(
    batch_repository: BatchRepository, batch_create: BatchCreate, created_by: str
) -> Batch:
    created_batch = await batch_repository.create_batch(
        batch_create, created_by, BatchState.CREATED
    )

    return created_batch


@pytest.mark.asyncio
async def test_create_batch_user_successful(batch_repository: BatchRepository):
    created_batch = await create_batch(
        batch_repository,
        BatchCreate(name="new batch", description="tralala"),
        created_by="user",
    )
    assert created_batch is not None
    assert created_batch.name is not None
    assert created_batch.name == "new batch"
    assert created_batch.description is not None
    assert created_batch.description == "tralala"
    assert created_batch.id is not None
    assert created_batch.book_ids == []
    assert created_batch.created_at is not None
    assert created_batch.modified_at is not None


@pytest.mark.asyncio
async def test_get_batch_by_id(batch_repository: BatchRepository):
    created_batch = await create_batch(
        batch_repository,
        BatchCreate(name="new batch", description="tralala"),
        created_by="user",
    )
    assert created_batch is not None

    retrieved_batch = await batch_repository.get_batch_by_id(created_batch.id)
    assert retrieved_batch is not None
    assert retrieved_batch.id == created_batch.id
    assert retrieved_batch.name == created_batch.name


@pytest.mark.asyncio
async def test_get_batch_by_id_returns_book_ids_sorted_by_created_at_desc(
    batch_repository: BatchRepository,
):
    created_batch = await create_batch(
        batch_repository,
        BatchCreate(name="new batch", description="tralala"),
        created_by="user",
    )
    assert created_batch is not None

    older_book = Book(
        batch_id=created_batch.id,
        created_by="user",
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
    )
    newer_book = Book(
        batch_id=created_batch.id,
        created_by="user",
        created_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
    )
    batch_repository.db.add(older_book)
    batch_repository.db.add(newer_book)
    await batch_repository.db.commit()

    retrieved_batch = await batch_repository.get_batch_by_id(created_batch.id)
    assert retrieved_batch is not None
    assert retrieved_batch.book_ids == [newer_book.id, older_book.id]


@pytest.mark.asyncio
async def test_get_batches_paginated(batch_repository: BatchRepository):
    created_batch1 = await create_batch(
        batch_repository,
        BatchCreate(name="new batch1", description="tralala"),
        created_by="user",
    )
    assert created_batch1 is not None
    created_batch2 = await create_batch(
        batch_repository,
        BatchCreate(name="new batch2", description="tralala"),
        created_by="user",
    )
    assert created_batch2 is not None

    created_batch3 = await create_batch(
        batch_repository,
        BatchCreate(name="new batch3", description="tralala"),
        created_by="user",
    )
    assert created_batch3 is not None

    batch_repository.db.add(Book(batch_id=created_batch1.id, created_by="user"))
    batch_repository.db.add(Book(batch_id=created_batch1.id, created_by="user"))
    batch_repository.db.add(Book(batch_id=created_batch2.id, created_by="user"))
    await batch_repository.db.commit()

    batches, total_count = await batch_repository.get_batches_paginated(is_admin=True)
    assert batches is not None
    assert total_count == 3
    counts_by_batch_id = {batch.id: num_books for batch, num_books in batches}
    assert counts_by_batch_id[created_batch1.id] == 2
    assert counts_by_batch_id[created_batch2.id] == 1
    assert counts_by_batch_id[created_batch3.id] == 0


@pytest.mark.asyncio
async def test_get_batches_paginated_filters_by_search_query_in_name_and_description(
    batch_repository: BatchRepository,
):
    by_name = await create_batch(
        batch_repository,
        BatchCreate(name="Alpha Ingest", description="normal"),
        created_by="user",
    )
    by_description = await create_batch(
        batch_repository,
        BatchCreate(name="Regular Batch", description="Contains ALPHA marker"),
        created_by="user",
    )
    await create_batch(
        batch_repository,
        BatchCreate(name="Beta Ingest", description="normal"),
        created_by="user",
    )

    batches, total_count = await batch_repository.get_batches_paginated(
        is_admin=True,
        search_query="alpha",
    )

    returned_ids = {batch.id for batch, _ in batches}
    assert total_count == 2
    assert returned_ids == {by_name.id, by_description.id}


@pytest.mark.asyncio
async def test_get_batches_paginated_search_query_applies_before_pagination(
    batch_repository: BatchRepository,
):
    await create_batch(
        batch_repository,
        BatchCreate(name="One", description="zzz"),
        created_by="user",
    )
    await create_batch(
        batch_repository,
        BatchCreate(name="Two", description="zzz"),
        created_by="user",
    )
    match = await create_batch(
        batch_repository,
        BatchCreate(name="Search Target", description="zzz"),
        created_by="user",
    )

    batches, total_count = await batch_repository.get_batches_paginated(
        is_admin=True,
        search_query="target",
        page=1,
        page_size=1,
    )

    assert total_count == 1
    assert len(batches) == 1
    assert batches[0][0].id == match.id


@pytest.mark.asyncio
async def test_get_batches_paginated_sorts_by_created_and_modified_timestamps(
    batch_repository: BatchRepository,
):
    oldest_created = await create_batch(
        batch_repository,
        BatchCreate(name="batch-old", description="desc"),
        created_by="user",
    )
    middle_created = await create_batch(
        batch_repository,
        BatchCreate(name="batch-mid", description="desc"),
        created_by="user",
    )
    newest_created = await create_batch(
        batch_repository,
        BatchCreate(name="batch-new", description="desc"),
        created_by="user",
    )

    oldest_created.created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    oldest_created.modified_at = datetime(2024, 1, 3, tzinfo=timezone.utc)
    middle_created.created_at = datetime(2024, 1, 2, tzinfo=timezone.utc)
    middle_created.modified_at = datetime(2024, 1, 2, tzinfo=timezone.utc)
    newest_created.created_at = datetime(2024, 1, 3, tzinfo=timezone.utc)
    newest_created.modified_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    await batch_repository.db.commit()

    by_created_desc, _ = await batch_repository.get_batches_paginated(
        is_admin=True,
        sort_by=TimestampSortField.CREATED_AT,
        sort_order=SortOrder.DESC,
    )
    by_created_asc, _ = await batch_repository.get_batches_paginated(
        is_admin=True,
        sort_by=TimestampSortField.CREATED_AT,
        sort_order=SortOrder.ASC,
    )
    by_modified_desc, _ = await batch_repository.get_batches_paginated(
        is_admin=True,
        sort_by=TimestampSortField.MODIFIED_AT,
        sort_order=SortOrder.DESC,
    )
    by_modified_asc, _ = await batch_repository.get_batches_paginated(
        is_admin=True,
        sort_by=TimestampSortField.MODIFIED_AT,
        sort_order=SortOrder.ASC,
    )

    assert [batch.id for batch, _ in by_created_desc] == [
        newest_created.id,
        middle_created.id,
        oldest_created.id,
    ]
    assert [batch.id for batch, _ in by_created_asc] == [
        oldest_created.id,
        middle_created.id,
        newest_created.id,
    ]
    assert [batch.id for batch, _ in by_modified_desc] == [
        oldest_created.id,
        middle_created.id,
        newest_created.id,
    ]
    assert [batch.id for batch, _ in by_modified_asc] == [
        newest_created.id,
        middle_created.id,
        oldest_created.id,
    ]


@pytest.mark.asyncio
async def test_update_batch_successful(batch_repository: BatchRepository):
    created_batch = await create_batch(
        batch_repository,
        BatchCreate(name="new batch", description="tralala"),
        created_by="user",
    )
    assert created_batch is not None

    batch_update_data = BatchUpdate(
        name="new name", description="new description", state=BatchState.IN_PROGRESS
    )
    updated_batch = await batch_repository.update_batch(
        created_batch.id, batch_update_data
    )

    assert updated_batch is not None
    assert updated_batch.id == created_batch.id

    assert updated_batch.name == "new name"
    assert updated_batch.description == "new description"


@pytest.mark.asyncio
async def test_update_batch_not_found(batch_repository: BatchRepository):

    batch_update_data = BatchUpdate(
        name="new name", description="new description", state=BatchState.IN_PROGRESS
    )
    updated_batch = await batch_repository.update_batch(2139874234, batch_update_data)

    assert updated_batch is None


@pytest.mark.asyncio
async def test_update_batch_empty_description(batch_repository: BatchRepository):
    created_batch = await create_batch(
        batch_repository,
        BatchCreate(name="new batch", description="tralala"),
        created_by="user",
    )
    assert created_batch is not None

    batch_update_data = BatchUpdate(
        name="new name", description=None, state=BatchState.IN_PROGRESS
    )
    updated_batch = await batch_repository.update_batch(
        created_batch.id, batch_update_data
    )

    assert updated_batch is not None
    assert updated_batch.id == created_batch.id

    assert updated_batch.description is None


@pytest.mark.asyncio
async def test_delete_batch_not_exists(batch_repository: BatchRepository):

    deleted = await batch_repository.delete_batch(24892374)
    assert not deleted


@pytest.mark.asyncio
async def test_delete_batch(batch_repository: BatchRepository):
    created_batch = await create_batch(
        batch_repository,
        BatchCreate(name="new batch", description="tralala"),
        created_by="user",
    )
    assert created_batch is not None

    deleted = await batch_repository.delete_batch(created_batch.id)
    assert deleted

    retrieved_batch = await batch_repository.get_batch_by_id(created_batch.id)
    assert retrieved_batch is None
