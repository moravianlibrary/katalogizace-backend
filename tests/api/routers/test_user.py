from fastapi.testclient import TestClient


def test_register_login_and_current_user(client: TestClient):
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
    assert "user" in created_user["roles"]
    assert "read" in created_user["permissions"]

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


def test_update_user_requires_login(client: TestClient):
    response = client.patch("/users/1")
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


def test_current_user_requires_login(client: TestClient):
    response = client.get("/users/current-user")
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


def test_current_user_logged_in(client: TestClient, auth_headers):
    headers = auth_headers(email="dada@test.com")
    response = client.get("/users/current-user", headers=headers)
    assert response.status_code == 200
    response_dict = response.json()

    assert response_dict["email"]
    assert response_dict["id"]
    assert response_dict["email"] == "dada@test.com"


def test_update_user(client: TestClient, auth_headers):
    response = client.patch(
        "users/1", headers=auth_headers(), json={"full_name": "JOE MAMA"}
    )
    assert response.status_code == 200
    updated_user_response = client.get("/users/current-user", headers=auth_headers())
    assert updated_user_response.status_code == 200
    assert updated_user_response.json()["full_name"] == "JOE MAMA"
