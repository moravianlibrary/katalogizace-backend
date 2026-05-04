import pytest
from fastapi.testclient import TestClient
from app.core.dependencies import get_db
from app.api.main import app
from app.api.limiter import limiter
from tests.test_db import get_test_session, reset_database
from tests.test_db import TestingSessionLocal
from app.models.user import User
from app.core.auth import get_password_hash
from app.domain.enums.user import UserRole


@pytest.fixture
def auth_headers(client, admin_auth_headers):
    def _make_auth_headers(
        email="user@example.com",
        full_name="User",
    ):
        register = client.post(
            "/users/register",
            headers=admin_auth_headers,
            json={"email": email, "full_name": full_name},
        )
        password = register.json()["password"]
        login = client.post(
            "/users/login",
            data={"username": email, "password": password},
        )
        token = login.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _make_auth_headers


@pytest.fixture
def user_with_write_auth_headers(client):
    email = "joe@mama.com"
    password = "secret123"

    with TestingSessionLocal() as db:
        user = User(
            email=email,
            full_name="Johny",
            hashed_password=get_password_hash(password),
            role=UserRole.ADMIN,
        )
        db.add(user)
        db.commit()

    login = client.post("/users/login", data={"username": email, "password": password})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def non_admin_user_headers(client):
    email = "joe@mama.com"
    password = "secret123"

    with TestingSessionLocal() as db:
        user = User(
            email=email,
            full_name="Johny",
            hashed_password=get_password_hash(password),
            role=UserRole.USER,
        )
        db.add(user)
        db.commit()

    login = client.post("/users/login", data={"username": email, "password": password})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_auth_headers(client):
    email = "admin@example.com"
    password = "secret123"

    with TestingSessionLocal() as db:
        user = User(
            email=email,
            full_name="Admin",
            hashed_password=get_password_hash(password),
            role=UserRole.ADMIN,
        )
        db.add(user)
        db.commit()

    login = client.post("/users/login", data={"username": email, "password": password})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def reset_test_db():
    reset_database()


@pytest.fixture(autouse=True)
def disable_rate_limiter():
    previous = limiter.enabled
    limiter.enabled = False
    try:
        yield
    finally:
        limiter.enabled = previous


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
