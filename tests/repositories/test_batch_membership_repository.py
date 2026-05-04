import pytest
from typing import Any, Generator

from app.domain.enums.batch import BatchState
from app.domain.enums.user import UserPermission, UserRole
from app.models.batch import Batch
from app.models.user import User
from app.repositories.batch_membership_repository import BatchMembershipRepository
from app.repositories.user_repository import UserRepository
from app.schemas.user.user import BatchPermissionUpdate, UserCreateInDB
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
    role: UserRole = UserRole.USER,
) -> User:
    return await user_repository.create_user(
        UserCreateInDB(
            email=email,
            full_name=full_name,
            hashed_password="hashed-pass",
            role=role,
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
async def test_replace_user_batch_permissions_replaces_all_batches(
    batch_membership_repository: BatchMembershipRepository,
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    batch_a = create_batch(name="Batch A", created_by=created.email)
    batch_b = create_batch(name="Batch B", created_by=created.email)

    await batch_membership_repository.set_user_batch_permissions(
        created.id, batch_a.id, [UserPermission.READ, UserPermission.WRITE]
    )
    await batch_membership_repository.set_user_batch_permissions(
        created.id, batch_b.id, [UserPermission.READ]
    )

    ok = await batch_membership_repository.replace_user_batch_permissions(
        created.id,
        [
            BatchPermissionUpdate(
                batch_id=batch_b.id,
                permissions=[UserPermission.WRITE, UserPermission.DELETE],
            )
        ],
    )

    assert ok
    grouped = await batch_membership_repository.get_user_batch_permissions_grouped(
        created.id
    )
    assert set(grouped.keys()) == {batch_b.id}
    assert set(grouped[batch_b.id].permissions) == {
        UserPermission.WRITE,
        UserPermission.DELETE,
    }


@pytest.mark.asyncio
async def test_replace_user_batch_permissions_accepts_empty_list(
    batch_membership_repository: BatchMembershipRepository,
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    batch = create_batch(created_by=created.email)

    await batch_membership_repository.set_user_batch_permissions(
        created.id, batch.id, [UserPermission.READ]
    )

    ok = await batch_membership_repository.replace_user_batch_permissions(
        created.id,
        [],
    )

    assert ok
    grouped = await batch_membership_repository.get_user_batch_permissions_grouped(
        created.id
    )
    assert grouped == {}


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


@pytest.mark.asyncio
async def test_get_batch_permissions_returns_user_info_with_permissions(
    batch_membership_repository: BatchMembershipRepository,
    user_repository: UserRepository,
):
    user_a = await create_user(
        user_repository,
        email="member-a@test.com",
        full_name="Member A",
        role=UserRole.USER,
    )
    user_b = await create_user(
        user_repository,
        email="member-b@test.com",
        full_name="Member B",
        role=UserRole.ADMIN,
    )
    batch = create_batch(created_by=user_a.email)

    await batch_membership_repository.set_user_batch_permissions(
        user_a.id, batch.id, [UserPermission.READ, UserPermission.WRITE]
    )
    await batch_membership_repository.set_user_batch_permissions(
        user_b.id, batch.id, [UserPermission.DELETE]
    )

    members = await batch_membership_repository.get_batch_permissions(batch)
    members_by_id = {member.id: member for member in members}

    assert set(members_by_id.keys()) == {user_a.id, user_b.id}
    assert members_by_id[user_a.id].email == "member-a@test.com"
    assert members_by_id[user_a.id].full_name == "Member A"
    assert members_by_id[user_a.id].role == UserRole.USER
    assert set(members_by_id[user_a.id].permissions) == {
        UserPermission.READ,
        UserPermission.WRITE,
    }
    assert members_by_id[user_b.id].email == "member-b@test.com"
    assert members_by_id[user_b.id].full_name == "Member B"
    assert members_by_id[user_b.id].role == UserRole.ADMIN
    assert members_by_id[user_b.id].permissions == [UserPermission.DELETE]
