from fastapi.testclient import TestClient

from app.domain.enums.batch import BatchState
from app.domain.enums.user import UserPermission
from app.models.batch import Batch
from app.models.user import BatchUserPermission, Permission
from tests.test_db import TestingSessionLocal


def test_register_and_login(client: TestClient, admin_auth_headers):
    response = client.post(
        "/users/register",
        headers=admin_auth_headers,
        json={
            "email": "tester@example.com",
            "full_name": "Test User",
        },
    )
    assert response.status_code == 200
    created_user = response.json()
    assert created_user["email"] == "tester@example.com"
    assert created_user["full_name"] == "Test User"
    assert created_user["role"] == "user"
    generated_password = created_user["password"]
    assert generated_password

    login_response = client.post(
        "/users/login",
        data={"username": "tester@example.com", "password": generated_password},
    )

    assert login_response.status_code == 200
    access_token = login_response.json()["access_token"]

    current_user_response = client.get(
        "/users/current-user", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert current_user_response.status_code == 200
    current_user = current_user_response.json()
    assert current_user["email"] == "tester@example.com"
    assert isinstance(current_user["batch_permissions"], list)


def test_list_users_requires_login(client: TestClient):
    response = client.get("/users/")
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


def test_list_users_forbidden_for_non_admin(client: TestClient, auth_headers):
    headers = auth_headers(email="dada@test.com")
    response = client.get("/users/?view=detail", headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient role privileges"


def test_reset_password_admin_happy_path(client: TestClient, admin_auth_headers):
    register = client.post(
        "/users/register",
        headers=admin_auth_headers,
        json={"email": "reset-target@example.com", "full_name": "Reset Target"},
    )
    assert register.status_code == 200
    user = register.json()
    user_id = user["id"]
    old_password = user["password"]

    reset = client.patch(
        f"/users/{user_id}/reset-password",
        headers=admin_auth_headers,
    )
    assert reset.status_code == 200
    reset_body = reset.json()
    assert reset_body["id"] == user_id
    assert reset_body["email"] == "reset-target@example.com"
    assert reset_body["password"]
    assert reset_body["password"] != old_password

    old_login = client.post(
        "/users/login",
        data={"username": "reset-target@example.com", "password": old_password},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/users/login",
        data={
            "username": "reset-target@example.com",
            "password": reset_body["password"],
        },
    )
    assert new_login.status_code == 200
    assert new_login.json().get("access_token")


def test_reset_password_forbidden_for_non_admin(
    client: TestClient, admin_auth_headers, non_admin_user_headers
):
    register = client.post(
        "/users/register",
        headers=admin_auth_headers,
        json={"email": "reset-target2@example.com", "full_name": "Reset Target 2"},
    )
    user_id = register.json()["id"]

    response = client.patch(
        f"/users/{user_id}/reset-password",
        headers=non_admin_user_headers,
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient role privileges"


def test_reset_password_returns_404_for_missing_user(
    client: TestClient, admin_auth_headers
):
    response = client.patch("/users/999999/reset-password", headers=admin_auth_headers)
    assert response.status_code == 404


def test_put_user_replaces_batch_permissions(client: TestClient, admin_auth_headers):
    register = client.post(
        "/users/register",
        headers=admin_auth_headers,
        json={"email": "replace-target@example.com", "full_name": "Replace Target"},
    )
    assert register.status_code == 200
    user = register.json()

    with TestingSessionLocal() as db:
        batch_a = Batch(
            name="Test workflow",
            description="testovaci davka",
            created_by=user["email"],
            state=BatchState.CREATED,
        )
        batch_b = Batch(
            name="MZK TEST",
            description=None,
            created_by=user["email"],
            state=BatchState.CREATED,
        )
        db.add(batch_a)
        db.add(batch_b)
        db.commit()
        db.refresh(batch_a)
        db.refresh(batch_b)

        read_permission = db.query(Permission).filter_by(name=UserPermission.READ.value).one()
        write_permission = db.query(Permission).filter_by(name=UserPermission.WRITE.value).one()
        delete_permission = db.query(Permission).filter_by(name=UserPermission.DELETE.value).one()
        db.add_all(
            [
                BatchUserPermission(
                    user_id=user["id"],
                    batch_id=batch_a.id,
                    permission_id=delete_permission.id,
                ),
                BatchUserPermission(
                    user_id=user["id"],
                    batch_id=batch_b.id,
                    permission_id=read_permission.id,
                ),
                BatchUserPermission(
                    user_id=user["id"],
                    batch_id=batch_b.id,
                    permission_id=write_permission.id,
                ),
            ]
        )
        db.commit()
        batch_a_id = batch_a.id
        batch_b_id = batch_b.id

    response = client.put(
        f"/users/{user['id']}",
        headers=admin_auth_headers,
        json={
            "email": user["email"],
            "full_name": user["full_name"],
            "role": user["role"],
            "batch_permissions": [
                {
                    "batch_id": batch_b_id,
                    "batch_name": "MZK TEST",
                    "description": None,
                    "permissions": ["read", "write"],
                }
            ],
        },
    )

    assert response.status_code == 200
    with TestingSessionLocal() as db:
        remaining = (
            db.query(BatchUserPermission)
            .filter(BatchUserPermission.user_id == user["id"])
            .all()
        )
        assert {item.batch_id for item in remaining} == {batch_b_id}
        assert all(item.batch_id != batch_a_id for item in remaining)


def test_put_user_empty_batch_permissions_removes_all(
    client: TestClient, admin_auth_headers
):
    register = client.post(
        "/users/register",
        headers=admin_auth_headers,
        json={"email": "clear-target@example.com", "full_name": "Clear Target"},
    )
    assert register.status_code == 200
    user = register.json()

    with TestingSessionLocal() as db:
        batch = Batch(
            name="Batch",
            description=None,
            created_by=user["email"],
            state=BatchState.CREATED,
        )
        db.add(batch)
        db.commit()
        db.refresh(batch)
        read_permission = db.query(Permission).filter_by(name=UserPermission.READ.value).one()
        db.add(
            BatchUserPermission(
                user_id=user["id"],
                batch_id=batch.id,
                permission_id=read_permission.id,
            )
        )
        db.commit()

    response = client.put(
        f"/users/{user['id']}",
        headers=admin_auth_headers,
        json={
            "full_name": user["full_name"],
            "role": user["role"],
            "batch_permissions": [],
        },
    )

    assert response.status_code == 200
    with TestingSessionLocal() as db:
        remaining = (
            db.query(BatchUserPermission)
            .filter(BatchUserPermission.user_id == user["id"])
            .all()
        )
        assert remaining == []
