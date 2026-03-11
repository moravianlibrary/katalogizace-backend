from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.exceptions import UserAlreadyExistsError, UserLoginError, UserNotFoundError
from app.schemas.user.user import UserCreate, UserPermission, UserRole
from app.services.user_service import DEFAULT_BATCH_PERMISSIONS, UserService


def make_user(
    *,
    user_id: int,
    email: str,
    full_name: str = "Test User",
    hashed_password: str = "hashed-password",
    roles: list[str] | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id,
        email=email,
        full_name=full_name,
        hashed_password=hashed_password,
        roles=[SimpleNamespace(name=role) for role in (roles or ["user"])],
    )


@pytest.fixture
def repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def membership_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def service(repo: AsyncMock, membership_repo: AsyncMock) -> UserService:
    return UserService(
        user_repository=repo,
        batch_membership_repository=membership_repo,
    )


@pytest.mark.asyncio
async def test_get_user_by_id_raises_when_missing(
    service: UserService, repo: AsyncMock
) -> None:
    repo.get_user_by_id.return_value = None

    with pytest.raises(UserNotFoundError):
        await service.get_user_by_id(42)


@pytest.mark.asyncio
async def test_register_user_raises_when_email_exists(
    service: UserService, repo: AsyncMock
) -> None:
    repo.get_user_by_email.return_value = make_user(user_id=1, email="dup@test.com")

    with pytest.raises(UserAlreadyExistsError):
        await service.register_user(
            UserCreate(
                email="dup@test.com",
                password="secret123",
                full_name="Duplicated User",
            )
        )

    repo.create_user.assert_not_awaited()


@pytest.mark.asyncio
async def test_register_user_hashes_password_assigns_default_role_and_batch_permissions(
    service: UserService, repo: AsyncMock, membership_repo: AsyncMock
) -> None:
    repo.get_user_by_email.return_value = None
    repo.create_user.return_value = make_user(user_id=7, email="new@test.com")
    repo.get_all_batch_ids.return_value = [10, 11]
    membership_repo.set_user_batch_permissions.return_value = True

    with patch("app.services.user_service.get_password_hash", return_value="hashed-x"):
        user = await service.register_user(
            UserCreate(
                email="new@test.com",
                password="secret123",
                full_name="Brand New",
            )
        )

    assert user.id == 7
    assert user.email == "new@test.com"
    assert user.roles == [UserRole.USER]

    created_payload = repo.create_user.await_args.args[0]
    assert created_payload.email == "new@test.com"
    assert created_payload.full_name == "Brand New"
    assert created_payload.hashed_password == "hashed-x"
    assert created_payload.roles == [UserRole.USER]

    assert membership_repo.set_user_batch_permissions.await_count == 2
    membership_repo.set_user_batch_permissions.assert_any_await(
        7, 10, DEFAULT_BATCH_PERMISSIONS
    )
    membership_repo.set_user_batch_permissions.assert_any_await(
        7, 11, DEFAULT_BATCH_PERMISSIONS
    )


@pytest.mark.asyncio
async def test_login_user_returns_bearer_token_for_valid_credentials(
    service: UserService, repo: AsyncMock
) -> None:
    repo.get_user_by_email.return_value = make_user(
        user_id=7,
        email="new@test.com",
        hashed_password="stored-hash",
        roles=["user", "admin"],
    )

    with (
        patch("app.services.user_service.verify_password", return_value=True),
        patch(
            "app.services.user_service.create_access_token", return_value="jwt-token"
        ) as create_token,
    ):
        token = await service.login_user("new@test.com", "secret123")

    assert token.access_token == "jwt-token"
    assert token.token_type == "bearer"
    create_token.assert_called_once()
    assert create_token.call_args.kwargs["data"] == {
        "sub": "new@test.com",
        "roles": ["user", "admin"],
    }


@pytest.mark.asyncio
async def test_login_user_raises_for_invalid_password(
    service: UserService, repo: AsyncMock
) -> None:
    repo.get_user_by_email.return_value = make_user(user_id=7, email="new@test.com")

    with patch("app.services.user_service.verify_password", return_value=False):
        with pytest.raises(UserLoginError):
            await service.login_user("new@test.com", "wrong-password")


@pytest.mark.asyncio
async def test_get_user_batch_permissions_returns_grouped_response(
    service: UserService, repo: AsyncMock, membership_repo: AsyncMock
) -> None:
    repo.get_user_by_id.return_value = make_user(user_id=5, email="reader@test.com")
    membership_repo.get_user_batch_permissions_grouped.return_value = {
        1: {
            "batch_id": 1,
            "batch_name": "Batch 1",
            "permissions": [UserPermission.READ.value, UserPermission.WRITE.value],
        }
    }

    response = await service.get_user_batch_permissions(5)

    assert response.user_id == 5
    assert len(response.items) == 1
    assert response.items[0].batch_id == 1
    assert response.items[0].permissions == [
        UserPermission.READ,
        UserPermission.WRITE,
    ]
