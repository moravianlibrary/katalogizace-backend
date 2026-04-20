import pytest
from typing import Any, Generator

from app.domain.enums.batch import BatchState
from app.domain.enums.user import UserRole
from app.models.batch import Batch
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user.user import UserCreateInDB, UserUpdate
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
async def test_get_all_batch_ids(user_repository: UserRepository):
    await create_user(user_repository)
    batch_a = create_batch(name="Batch A")
    batch_b = create_batch(name="Batch B")

    batch_ids = await user_repository.get_all_batch_ids()

    assert set(batch_ids) == {batch_a.id, batch_b.id}
