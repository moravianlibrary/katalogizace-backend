from fastapi.testclient import TestClient


def test_register_and_login(client: TestClient):
    response = client.post(
        "/users/register",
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
    client: TestClient, non_admin_user_headers
):
    register = client.post(
        "/users/register",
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
