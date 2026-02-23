from unittest.mock import AsyncMock, patch

import pytest
from types import SimpleNamespace

from app.exceptions import UserAlreadyExistsError, UserNotFoundError
from app.schemas.user.user import UserCreate, UserPermission, UserRole
from app.services.user_service import UserService


def make_user(
    *,
    user_id: int,
    email: str,
    full_name: str = "Test User",
    hashed_password: str = "hashed",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id,
        email=email,
        full_name=full_name,
        hashed_password=hashed_password,
        roles=[SimpleNamespace(name="user")],
        permissions=[SimpleNamespace(name="read")],
    )


@pytest.mark.asyncio
async def test_get_user_by_id_raises_when_missing():
    repo = AsyncMock()
    repo.get_user_by_id.return_value = None
    service = UserService(user_repository=repo)

    with pytest.raises(UserNotFoundError):
        await service.get_user_by_id(42)


@pytest.mark.asyncio
async def test_register_user_raises_when_email_exists():
    repo = AsyncMock()
    repo.get_user_by_email.return_value = make_user(user_id=1, email="dup@test.com")
    service = UserService(user_repository=repo)

    with pytest.raises(UserAlreadyExistsError):
        await service.register_user(
            UserCreate(
                email="dup@test.com",
                password="secret123",
                full_name="Duplicated",
            )
        )


@pytest.mark.asyncio
async def test_register_user_applies_default_role_and_permission():
    repo = AsyncMock()
    repo.get_user_by_email.return_value = None
    repo.create_user.return_value = make_user(user_id=7, email="new@test.com")
    service = UserService(user_repository=repo)

    with patch("app.services.user_service.get_password_hash", return_value="hashed-x"):
        user = await service.register_user(
            UserCreate(
                email="new@test.com",
                password="secret123",
                full_name="Brand New",
            )
        )

    assert user.email == "new@test.com"
    assert user.roles == [UserRole.USER]
    assert user.permissions == [UserPermission.READ]

    called_payload = repo.create_user.await_args.args[0]
    assert called_payload.hashed_password == "hashed-x"
    assert called_payload.roles == [UserRole.USER]
    assert called_payload.permissions == [UserPermission.READ]
