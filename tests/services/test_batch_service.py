from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.domain.enums.batch import BatchState
from app.domain.enums.sort import SortOrder, TimestampSortField
from app.domain.enums.user import UserPermission, UserRole
from app.exceptions import BatchCreationError, BatchNotFoundError
from app.schemas.batch import BatchCreate, BatchUpdate
from app.schemas.user.user import BatchPermissionRequest, UserBatchPermissions
from app.services.batch_service import BatchService, DEFAULT_BATCH_PERMISSIONS


def make_batch(
    *,
    batch_id: int = 1,
    name: str = "Batch 1",
    description: str | None = "Test batch",
    created_by: str = "owner@example.com",
    state: BatchState = BatchState.CREATED,
    book_ids: list[int] | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=batch_id,
        name=name,
        description=description,
        created_by=created_by,
        state=state,
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        modified_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
        book_ids=book_ids if book_ids is not None else [],
    )


@pytest.fixture
def batch_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def membership_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def user_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def s3_client() -> MagicMock:
    return MagicMock()


@pytest.fixture
def service(
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
    user_repo: AsyncMock,
    s3_client: MagicMock,
) -> BatchService:
    return BatchService(
        batch_repository=batch_repo,
        s3_storage_client=s3_client,
        user_repository=user_repo,
        batch_membership_repository=membership_repo,
    )


@pytest.mark.asyncio
async def test_create_batch_raises_when_repository_returns_none(
    service: BatchService,
    batch_repo: AsyncMock,
) -> None:
    batch_repo.create_batch.return_value = None

    with pytest.raises(BatchCreationError):
        await service.create_batch(
            BatchCreate(name="Batch A", description="desc"),
            created_by="creator@example.com",
            creator_id=10,
        )

    service.batch_repository.db.rollback.assert_awaited_once()
    service.batch_repository.db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_batch_raises_when_default_permissions_assignment_fails(
    service: BatchService,
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
) -> None:
    batch_repo.create_batch.return_value = make_batch(batch_id=12)
    membership_repo.set_user_batch_permissions.return_value = False

    with pytest.raises(BatchCreationError):
        await service.create_batch(
            BatchCreate(name="Batch A", description="desc"),
            created_by="creator@example.com",
            creator_id=99,
        )

    service.batch_repository.db.rollback.assert_awaited_once()
    service.batch_repository.db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_batch_persists_and_assigns_default_permissions(
    service: BatchService,
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
) -> None:
    batch_repo.create_batch.return_value = make_batch(batch_id=77, name="New Batch")
    membership_repo.set_user_batch_permissions.return_value = True

    created = await service.create_batch(
        BatchCreate(name="New Batch", description="desc"),
        created_by="creator@example.com",
        creator_id=5,
    )

    assert created.batch_id == 77
    assert created.name == "New Batch"
    batch_repo.create_batch.assert_awaited_once_with(
        batch=BatchCreate(name="New Batch", description="desc"),
        created_by="creator@example.com",
        state=BatchState.CREATED,
        auto_commit=False,
    )
    membership_repo.set_user_batch_permissions.assert_awaited_once_with(
        5,
        77,
        DEFAULT_BATCH_PERMISSIONS,
        auto_commit=False,
    )
    service.batch_repository.db.commit.assert_awaited_once()
    service.batch_repository.db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_batch_by_id_raises_when_missing(
    service: BatchService,
    batch_repo: AsyncMock,
) -> None:
    batch_repo.get_batch_by_id.return_value = None

    with pytest.raises(BatchNotFoundError):
        await service.get_batch_by_id(404)


@pytest.mark.asyncio
async def test_get_batch_by_id_returns_num_books_from_book_ids(
    service: BatchService,
    batch_repo: AsyncMock,
) -> None:
    batch_repo.get_batch_by_id.return_value = make_batch(batch_id=10, book_ids=[1, 2, 3])

    batch = await service.get_batch_by_id(10)

    assert batch.batch_id == 10
    assert batch.book_ids == [1, 2, 3]
    assert batch.num_books == 3


@pytest.mark.asyncio
async def test_get_batches_paginated_builds_permissions_and_pagination_flags_for_admin(
    service: BatchService,
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
) -> None:
    batch_repo.get_batches_paginated.return_value = (
        [
            (make_batch(batch_id=1, name="A"), 2),
            (make_batch(batch_id=2, name="B"), 0),
        ],
        5,
    )
    membership_repo.get_user_batches_permissions.return_value = {
        1: [UserPermission.READ, UserPermission.WRITE]
    }

    batches, total, has_next, has_prev = await service.get_batches_paginated(
        user_id=15,
        page=2,
        page_size=2,
        email="u@example.com",
        role=UserRole.ADMIN,
    )

    assert total == 5
    assert has_next is True
    assert has_prev is True
    assert [batch.batch_id for batch in batches] == [1, 2]
    assert batches[0].num_books == 2
    assert batches[0].permissions == [UserPermission.READ, UserPermission.WRITE]
    assert batches[1].permissions == []

    batch_repo.get_batches_paginated.assert_awaited_once_with(
        page=2,
        page_size=2,
        email="u@example.com",
        user_id=15,
        is_admin=True,
        search_query=None,
        batch_state=None,
        sort_by=TimestampSortField.MODIFIED_AT,
        sort_order=SortOrder.DESC,
    )
    membership_repo.get_user_batches_permissions.assert_awaited_once_with(
        15,
        batch_ids=[1, 2],
    )


@pytest.mark.asyncio
async def test_get_batches_paginated_sets_admin_false_without_admin_role(
    service: BatchService,
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
) -> None:
    batch_repo.get_batches_paginated.return_value = ([], 0)
    membership_repo.get_user_batches_permissions.return_value = {}

    batches, total, has_next, has_prev = await service.get_batches_paginated(
        user_id=7,
        page=1,
        page_size=20,
        role=UserRole.USER,
    )

    assert batches == []
    assert total == 0
    assert has_next is False
    assert has_prev is False
    assert batch_repo.get_batches_paginated.await_args.kwargs["is_admin"] is False


@pytest.mark.asyncio
async def test_update_batch_raises_when_missing(
    service: BatchService,
    batch_repo: AsyncMock,
) -> None:
    batch_repo.update_batch.return_value = None

    with pytest.raises(BatchNotFoundError):
        await service.update_batch(
            123,
            BatchUpdate(name="updated", description="updated", state=BatchState.IN_PROGRESS),
        )


@pytest.mark.asyncio
async def test_update_batch_returns_updated_model(
    service: BatchService,
    batch_repo: AsyncMock,
) -> None:
    batch_repo.update_batch.return_value = make_batch(
        batch_id=8,
        name="updated",
        description="updated",
        state=BatchState.IN_PROGRESS,
    )

    updated = await service.update_batch(
        8,
        BatchUpdate(name="updated", description="updated", state=BatchState.IN_PROGRESS),
    )

    assert updated is not None
    assert updated.batch_id == 8
    assert updated.state == BatchState.IN_PROGRESS


@pytest.mark.asyncio
async def test_delete_batch_raises_when_missing(
    service: BatchService,
    batch_repo: AsyncMock,
) -> None:
    batch_repo.get_batch_by_id.return_value = None

    with pytest.raises(BatchNotFoundError):
        await service.delete_batch(9)


@pytest.mark.asyncio
async def test_delete_batch_deletes_images_for_all_books_when_deleted(
    service: BatchService,
    batch_repo: AsyncMock,
    s3_client: MagicMock,
) -> None:
    batch_repo.get_batch_by_id.return_value = make_batch(batch_id=3, book_ids=[10, 11, 12])
    batch_repo.delete_batch.return_value = True

    deleted = await service.delete_batch(3)

    assert deleted is True
    batch_repo.delete_batch.assert_awaited_once_with(3)
    s3_client.delete_book_images.assert_any_call(10)
    s3_client.delete_book_images.assert_any_call(11)
    s3_client.delete_book_images.assert_any_call(12)
    assert s3_client.delete_book_images.call_count == 3


@pytest.mark.asyncio
async def test_delete_batch_skips_s3_cleanup_when_delete_fails(
    service: BatchService,
    batch_repo: AsyncMock,
    s3_client: MagicMock,
) -> None:
    batch_repo.get_batch_by_id.return_value = make_batch(batch_id=3, book_ids=[10])
    batch_repo.delete_batch.return_value = False

    deleted = await service.delete_batch(3)

    assert deleted is False
    s3_client.delete_book_images.assert_not_called()


@pytest.mark.asyncio
async def test_bulk_add_batch_members_raises_when_batch_missing(
    service: BatchService,
    batch_repo: AsyncMock,
) -> None:
    batch_repo.get_batch_by_id.return_value = None

    with pytest.raises(BatchNotFoundError):
        await service.bulk_add_batch_members(1, [])


@pytest.mark.asyncio
async def test_bulk_add_batch_members_delegates_to_membership_repository(
    service: BatchService,
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
) -> None:
    batch = make_batch(batch_id=20)
    requests = [
        BatchPermissionRequest(user_id=7, permissions=[UserPermission.READ]),
        BatchPermissionRequest(user_id=8, permissions=[UserPermission.WRITE]),
    ]
    batch_repo.get_batch_by_id.return_value = batch
    membership_repo.bulk_add_membership.return_value = 3

    inserted = await service.bulk_add_batch_members(20, requests)

    assert inserted == 3
    membership_repo.bulk_add_membership.assert_awaited_once_with(batch, requests)


@pytest.mark.asyncio
async def test_bulk_update_batch_members_delegates_to_membership_repository(
    service: BatchService,
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
) -> None:
    batch = make_batch(batch_id=21)
    requests = [BatchPermissionRequest(user_id=7, permissions=[UserPermission.DELETE])]
    batch_repo.get_batch_by_id.return_value = batch
    membership_repo.bulk_update_membership.return_value = 1

    updated = await service.bulk_update_batch_members(21, requests)

    assert updated == 1
    membership_repo.bulk_update_membership.assert_awaited_once_with(batch, requests)


@pytest.mark.asyncio
async def test_bulk_delete_batch_members_delegates_to_membership_repository(
    service: BatchService,
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
) -> None:
    batch = make_batch(batch_id=22)
    batch_repo.get_batch_by_id.return_value = batch
    membership_repo.bulk_delete_membership.return_value = 2

    deleted = await service.bulk_delete_batch_members(22, [7, 8])

    assert deleted == 2
    membership_repo.bulk_delete_membership.assert_awaited_once_with(batch, [7, 8])


@pytest.mark.asyncio
async def test_get_batch_members_raises_when_batch_missing(
    service: BatchService,
    batch_repo: AsyncMock,
) -> None:
    batch_repo.get_batch_by_id.return_value = None

    with pytest.raises(BatchNotFoundError):
        await service.get_batch_members(55)


@pytest.mark.asyncio
async def test_get_batch_members_returns_membership_permissions(
    service: BatchService,
    batch_repo: AsyncMock,
    membership_repo: AsyncMock,
) -> None:
    batch = make_batch(batch_id=9)
    expected = [
        UserBatchPermissions(
            id=1,
            email="u1@test.com",
            full_name="User One",
            role=UserRole.USER,
            permissions=[UserPermission.READ],
        ),
        UserBatchPermissions(
            id=2,
            email="u2@test.com",
            full_name="User Two",
            role=UserRole.USER,
            permissions=[UserPermission.WRITE],
        ),
    ]
    batch_repo.get_batch_by_id.return_value = batch
    membership_repo.get_batch_permissions.return_value = expected

    members = await service.get_batch_members(9)

    assert members == expected
    membership_repo.get_batch_permissions.assert_awaited_once_with(batch)
