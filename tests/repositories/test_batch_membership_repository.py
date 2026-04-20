import pytest
from typing import Any, Generator

from app.domain.enums.batch import BatchState
from app.domain.enums.user import UserPermission, UserRole
from app.models.batch import Batch
from app.models.user import User
from app.repositories.batch_membership_repository import BatchMembershipRepository
from app.repositories.user_repository import UserRepository
from app.schemas.user.user import UserCreateInDB
from tests.test_db import AsyncSessionAdapter, TestingSessionLocal, reset_database


@pytest.fixture
def batch_membership_repository() -> Generator[BatchMembershipRepository, Any, Any]:
    reset_database()
    session = TestingSessionLocal()
    adapter = AsyncSessionAdapter(session)
    repo = BatchMembershipRepository(db=adapter)
    try:
        yield repo
    finally:
        session.close()


@pytest.fixture
def user_repository() -> Generator[UserRepository, Any, Any]:
    session = TestingSessionLocal()
    adapter = AsyncSessionAdapter(session)
    repo = UserRepository(db=adapter)
    try:
        yield repo
    finally:
        session.close()


async def create_user(
    user_repository: UserRepository,
    *,
    email: str = "repo@test.com",
    full_name: str = "Repo User",
    roles: list[UserRole] | None = None,
) -> User:
    return await user_repository.create_user(
        UserCreateInDB(
            email=email,
            full_name=full_name,
            hashed_password="hashed-pass",
            roles=roles or [UserRole.USER],
        )
    )


def create_batch(*, name: str = "Batch A", created_by: str = "repo@test.com") -> Batch:
    with TestingSessionLocal() as session:
        batch = Batch(
            name=name,
            description="desc",
            created_by=created_by,
            state=BatchState.CREATED,
        )
        session.add(batch)
        session.commit()
        session.refresh(batch)
        return batch


@pytest.mark.asyncio
async def test_set_user_batch_permissions_and_check(
    batch_membership_repository: BatchMembershipRepository,
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    batch = create_batch(created_by=created.email)

    ok = await batch_membership_repository.set_user_batch_permissions(
        created.id, batch.id, [UserPermission.READ, UserPermission.WRITE]
    )
    assert ok

    can_read = await batch_membership_repository.has_user_batch_permission(
        created.id, batch.id, UserPermission.READ
    )
    can_write = await batch_membership_repository.has_user_batch_permission(
        created.id, batch.id, UserPermission.WRITE
    )
    can_delete = await batch_membership_repository.has_user_batch_permission(
        created.id, batch.id, UserPermission.DELETE
    )

    assert can_read is True
    assert can_write is True
    assert can_delete is False


@pytest.mark.asyncio
async def test_set_user_batch_permissions_replaces_existing(
    batch_membership_repository: BatchMembershipRepository,
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    batch = create_batch(created_by=created.email)

    ok = await batch_membership_repository.set_user_batch_permissions(
        created.id, batch.id, [UserPermission.READ, UserPermission.WRITE]
    )
    assert ok

    ok = await batch_membership_repository.set_user_batch_permissions(
        created.id, batch.id, [UserPermission.DELETE]
    )
    assert ok

    grouped = await batch_membership_repository.get_user_batch_permissions_grouped(
        created.id
    )
    assert len(grouped) == 1
    assert grouped[batch.id].batch_id == batch.id
    assert grouped[batch.id].permissions == [UserPermission.DELETE]


@pytest.mark.asyncio
async def test_get_user_batch_permissions_grouped(
    batch_membership_repository: BatchMembershipRepository,
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    batch_a = create_batch(name="Batch A", created_by=created.email)
    batch_b = create_batch(name="Batch B", created_by=created.email)

    await batch_membership_repository.set_user_batch_permissions(
        created.id, batch_a.id, [UserPermission.READ]
    )
    await batch_membership_repository.set_user_batch_permissions(
        created.id, batch_b.id, [UserPermission.WRITE, UserPermission.DELETE]
    )

    grouped = await batch_membership_repository.get_user_batch_permissions_grouped(
        created.id
    )
    assert len(grouped) == 2

    grouped_map = {item.batch_name: set(item.permissions) for item in grouped.values()}
    assert grouped_map["Batch A"] == {UserPermission.READ}
    assert grouped_map["Batch B"] == {UserPermission.WRITE, UserPermission.DELETE}


@pytest.mark.asyncio
async def test_set_user_batch_permissions_returns_false_for_missing_entities(
    batch_membership_repository: BatchMembershipRepository,
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    batch = create_batch(created_by=created.email)

    assert (
        await batch_membership_repository.set_user_batch_permissions(
            9999, batch.id, [UserPermission.READ]
        )
        is False
    )
    assert (
        await batch_membership_repository.set_user_batch_permissions(
            created.id, 9999, [UserPermission.READ]
        )
        is False
    )
