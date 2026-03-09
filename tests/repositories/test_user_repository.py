import pytest
from typing import Any, Generator

from app.models.batch import Batch, BatchState
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user.user import UserCreateInDB, UserPermission, UserRole, UserUpdate
from tests.test_db import AsyncSessionAdapter, TestingSessionLocal, reset_database


@pytest.fixture
def user_repository() -> Generator[UserRepository, Any, Any]:
    reset_database()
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
async def test_create_user_assigns_roles(user_repository: UserRepository):
    created = await create_user(user_repository)
    assert created.id is not None
    assert created.email == "repo@test.com"
    assert {role.name for role in created.roles} == {"user"}


@pytest.mark.asyncio
async def test_get_user_by_email(user_repository: UserRepository):
    await create_user(user_repository)
    fetched = await user_repository.get_user_by_email("repo@test.com")
    assert fetched is not None
    assert fetched.email == "repo@test.com"
    assert {role.name for role in fetched.roles} == {"user"}


@pytest.mark.asyncio
async def test_get_user_by_id(user_repository: UserRepository):
    created = await create_user(user_repository)
    fetched = await user_repository.get_user_by_id(created.id)
    assert fetched is not None
    assert fetched.id == created.id


@pytest.mark.asyncio
async def test_update_user(user_repository: UserRepository):
    created = await create_user(user_repository)
    updated = await user_repository.update_user(
        created.id, UserUpdate(full_name="Updated")
    )
    assert updated is not None
    assert updated.full_name == "Updated"


@pytest.mark.asyncio
async def test_delete_user_existing(user_repository: UserRepository):
    created = await create_user(user_repository)
    deleted = await user_repository.delete_user(created.id)
    assert deleted
    assert await user_repository.get_user_by_id(created.id) is None


@pytest.mark.asyncio
async def test_get_user_stats(user_repository: UserRepository):
    await create_user(user_repository)
    stats = await user_repository.get_user_stats()
    assert stats["total_users"] == 1


@pytest.mark.asyncio
async def test_get_all_users(user_repository: UserRepository):
    await create_user(user_repository)
    await create_user(user_repository, email="userB@test.com", full_name="User Bobby")
    all_users = await user_repository.get_all_users()
    assert len(all_users) == 2


@pytest.mark.asyncio
async def test_update_user_returns_none_for_missing_user(
    user_repository: UserRepository,
):
    updated = await user_repository.update_user(9999, UserUpdate(full_name="No One"))
    assert updated is None


@pytest.mark.asyncio
async def test_update_user_roles_updates_roles(user_repository: UserRepository):
    created = await create_user(user_repository)
    updated = await user_repository.update_user_roles(created.id, [UserRole.ADMIN])
    assert updated is not None
    assert {role.name for role in updated.roles} == {"admin"}


@pytest.mark.asyncio
async def test_set_user_batch_permissions_and_check(user_repository: UserRepository):
    created = await create_user(user_repository)
    batch = create_batch(created_by=created.email)

    ok = await user_repository.set_user_batch_permissions(
        created.id, batch.id, [UserPermission.READ, UserPermission.WRITE]
    )
    assert ok

    can_read = await user_repository.has_user_batch_permission(
        created.id, batch.id, UserPermission.READ
    )
    can_write = await user_repository.has_user_batch_permission(
        created.id, batch.id, UserPermission.WRITE
    )
    can_delete = await user_repository.has_user_batch_permission(
        created.id, batch.id, UserPermission.DELETE
    )

    assert can_read is True
    assert can_write is True
    assert can_delete is False


@pytest.mark.asyncio
async def test_set_user_batch_permissions_replaces_existing(
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    batch = create_batch(created_by=created.email)

    ok = await user_repository.set_user_batch_permissions(
        created.id, batch.id, [UserPermission.READ, UserPermission.WRITE]
    )
    assert ok

    ok = await user_repository.set_user_batch_permissions(
        created.id, batch.id, [UserPermission.DELETE]
    )
    assert ok

    grouped = await user_repository.get_user_batch_permissions_grouped(created.id)
    assert len(grouped) == 1
    assert grouped[0].batch_id == batch.id
    assert grouped[0].permissions == [UserPermission.DELETE]


@pytest.mark.asyncio
async def test_get_user_batch_permissions_grouped(user_repository: UserRepository):
    created = await create_user(user_repository)
    batch_a = create_batch(name="Batch A", created_by=created.email)
    batch_b = create_batch(name="Batch B", created_by=created.email)

    await user_repository.set_user_batch_permissions(
        created.id, batch_a.id, [UserPermission.READ]
    )
    await user_repository.set_user_batch_permissions(
        created.id, batch_b.id, [UserPermission.WRITE, UserPermission.DELETE]
    )

    grouped = await user_repository.get_user_batch_permissions_grouped(created.id)
    assert len(grouped) == 2

    grouped_map = {item.batch_name: set(item.permissions) for item in grouped}
    assert grouped_map["Batch A"] == {UserPermission.READ}
    assert grouped_map["Batch B"] == {UserPermission.WRITE, UserPermission.DELETE}


@pytest.mark.asyncio
async def test_set_user_batch_permissions_returns_false_for_missing_entities(
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    batch = create_batch(created_by=created.email)

    assert (
        await user_repository.set_user_batch_permissions(
            9999, batch.id, [UserPermission.READ]
        )
        is False
    )
    assert (
        await user_repository.set_user_batch_permissions(
            created.id, 9999, [UserPermission.READ]
        )
        is False
    )
