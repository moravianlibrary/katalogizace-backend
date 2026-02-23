import pytest

from app.repositories.user_repository import UserRepository
from app.schemas.user.user import UserCreateInDB, UserPermission, UserRole, UserUpdate
from tests.test_db import AsyncSessionAdapter, TestingSessionLocal, reset_database
from typing import Generator, Any
from app.models.user import User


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
    permissions: list[UserPermission] | None = None,
) -> User:
    created = await user_repository.create_user(
        UserCreateInDB(
            email=email,
            full_name=full_name,
            hashed_password="hashed-pass",
            roles=roles or [UserRole.USER],
            permissions=permissions or [UserPermission.READ, UserPermission.WRITE],
        )
    )
    return created


@pytest.mark.asyncio
async def test_create_user_assigns_roles_and_permissions(
    user_repository: UserRepository,
):
    created = await create_user(user_repository)

    assert created.id is not None
    assert created.email == "repo@test.com"
    assert {role.name for role in created.roles} == {"user"}
    assert {perm.name for perm in created.permissions} == {"read", "write"}


@pytest.mark.asyncio
async def test_get_user_by_email(user_repository: UserRepository):
    created = await create_user(user_repository)

    assert created.id is not None
    assert created.email == "repo@test.com"
    assert {role.name for role in created.roles} == {"user"}
    assert {perm.name for perm in created.permissions} == {"read", "write"}

    fetched_user = await user_repository.get_user_by_email("repo@test.com")

    assert fetched_user is not None
    assert fetched_user.id is not None
    assert fetched_user.email == "repo@test.com"
    assert {role.name for role in fetched_user.roles} == {"user"}
    assert {perm.name for perm in fetched_user.permissions} == {"read", "write"}


@pytest.mark.asyncio
async def test_get_user_by_id(user_repository: UserRepository):
    created = await create_user(user_repository)

    assert created.id is not None
    assert created.email == "repo@test.com"
    assert {role.name for role in created.roles} == {"user"}
    assert {perm.name for perm in created.permissions} == {"read", "write"}

    fetched_user = await user_repository.get_user_by_id(created.id)

    assert fetched_user is not None
    assert fetched_user.id is not None
    assert fetched_user.id == created.id
    assert fetched_user.email == "repo@test.com"
    assert {role.name for role in fetched_user.roles} == {"user"}
    assert {perm.name for perm in fetched_user.permissions} == {"read", "write"}


@pytest.mark.asyncio
async def test_update_user(user_repository: UserRepository):
    created = await create_user(user_repository)

    assert created.id is not None
    assert created.email == "repo@test.com"
    assert {role.name for role in created.roles} == {"user"}
    assert {perm.name for perm in created.permissions} == {"read", "write"}

    update_payload = UserUpdate(full_name="Updated user")
    updated_user: User | None = await user_repository.update_user(
        created.id, update_payload
    )

    assert updated_user is not None
    assert updated_user.id is not None
    assert updated_user.id == created.id
    assert updated_user.full_name is not None

    assert updated_user.full_name == update_payload.full_name


@pytest.mark.asyncio
async def test_delete_user_existing(user_repository: UserRepository):
    created = await create_user(user_repository)

    assert created.id is not None
    assert created.email == "repo@test.com"
    assert {role.name for role in created.roles} == {"user"}
    assert {perm.name for perm in created.permissions} == {"read", "write"}

    deleted = await user_repository.delete_user(created.id)

    assert deleted

    fetched_deleted_user = await user_repository.get_user_by_id(created.id)

    assert fetched_deleted_user is None


@pytest.mark.asyncio
async def test_get_user_stats(user_repository: UserRepository):
    created = await create_user(user_repository)

    assert created.id is not None
    assert created.email == "repo@test.com"
    assert {role.name for role in created.roles} == {"user"}
    assert {perm.name for perm in created.permissions} == {"read", "write"}

    stats = await user_repository.get_user_stats()
    assert stats is not None

    assert stats.get("total_users", None)
    assert stats.get("total_users", None) == 1


@pytest.mark.asyncio
async def test_get_all_users(user_repository: UserRepository):
    userA = await create_user(user_repository)

    assert userA.id is not None
    assert userA.email == "repo@test.com"
    assert {role.name for role in userA.roles} == {"user"}
    assert {perm.name for perm in userA.permissions} == {"read", "write"}

    userB = await create_user(
        user_repository,
        email="userB@test.com",
        full_name="User Bobby",
    )

    assert userB.id is not None
    assert userB.email == "userB@test.com"
    assert {role.name for role in userB.roles} == {"user"}
    assert {perm.name for perm in userB.permissions} == {"read", "write"}

    all_users = await user_repository.get_all_users()
    assert all_users is not None

    assert len(all_users) == 2


@pytest.mark.asyncio
async def test_get_all_users_no_users(user_repository: UserRepository):

    all_users = await user_repository.get_all_users()
    assert len(all_users) == 0


@pytest.mark.asyncio
async def test_update_user_returns_none_for_missing_user(
    user_repository: UserRepository,
):
    updated = await user_repository.update_user(
        user_id=9999,
        user_update=UserUpdate(full_name="No One"),
    )
    assert updated is None


@pytest.mark.asyncio
async def test_get_user_by_email_returns_none_for_missing_user(
    user_repository: UserRepository,
):
    fetched = await user_repository.get_user_by_email("missing@test.com")
    assert fetched is None


@pytest.mark.asyncio
async def test_get_user_by_id_returns_none_for_missing_user(
    user_repository: UserRepository,
):
    fetched = await user_repository.get_user_by_id(9999)
    assert fetched is None


@pytest.mark.asyncio
async def test_delete_user_returns_false_for_missing_user(
    user_repository: UserRepository,
):
    deleted = await user_repository.delete_user(9999)
    assert deleted is False


@pytest.mark.asyncio
async def test_update_user_roles_updates_roles(
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    updated = await user_repository.update_user_roles(created.id, [UserRole.ADMIN])

    assert updated is not None
    assert {role.name for role in updated.roles} == {"admin"}


@pytest.mark.asyncio
async def test_update_user_roles_returns_none_for_missing_user(
    user_repository: UserRepository,
):
    updated = await user_repository.update_user_roles(9999, [UserRole.ADMIN])
    assert updated is None


@pytest.mark.asyncio
async def test_update_user_permissions_updates_permissions(
    user_repository: UserRepository,
):
    created = await create_user(user_repository)
    updated = await user_repository.update_user_permissions(
        created.id, [UserPermission.DELETE, UserPermission.SAVE]
    )

    assert updated is not None
    assert {perm.name for perm in updated.permissions} == {"delete", "save"}


@pytest.mark.asyncio
async def test_update_user_permissions_returns_none_for_missing_user(
    user_repository: UserRepository,
):
    updated = await user_repository.update_user_permissions(9999, [UserPermission.READ])
    assert updated is None
