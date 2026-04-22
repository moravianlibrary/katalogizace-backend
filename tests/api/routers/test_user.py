from fastapi.testclient import TestClient


def test_register_and_login(client: TestClient):
    response = client.post(
        "/users/register",
        json={
            "email": "tester@example.com",
            "password": "secret123",
            "full_name": "Test User",
        },
    )
    assert response.status_code == 200
    created_user = response.json()
    assert created_user["email"] == "tester@example.com"
    assert created_user["full_name"] == "Test User"
    assert created_user["role"] == "user"

    login_response = client.post(
        "/users/login",
        data={"username": "tester@example.com", "password": "secret123"},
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
    response = client.get("/users/", headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient role privileges"
