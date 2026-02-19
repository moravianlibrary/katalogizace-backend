import os

import pytest
from fastapi.testclient import TestClient
from app.api.deps import get_db
from app.api.main import app
from tests.test_db import get_test_session, reset_database
from tests.test_db import TestingSessionLocal
from app.models.user import User, Role, Permission
from app.core.auth import get_password_hash

# env var that needs to be set
os.environ.setdefault("PASSWD_SECRET_KEY", "test-secret-key")


@pytest.fixture
def auth_headers(client):
    def _make_auth_headers(
        email="user@example.com",
        password="secret123",
        full_name="User",
    ):
        client.post(
            "/users/register",
            json={"email": email, "password": password, "full_name": full_name},
        )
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
        user_role = db.query(Role).filter(Role.name == "user").one()
        perms = db.query(Permission).all()
        user = User(
            email=email,
            full_name="Johny",
            hashed_password=get_password_hash(password),
            roles=[user_role],
            permissions=perms,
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
        admin_role = db.query(Role).filter(Role.name == "admin").one()
        perms = db.query(Permission).all()
        user = User(
            email=email,
            full_name="Admin",
            hashed_password=get_password_hash(password),
            roles=[admin_role],
            permissions=perms,
        )
        db.add(user)
        db.commit()

    login = client.post("/users/login", data={"username": email, "password": password})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def reset_test_db():
    reset_database()


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
