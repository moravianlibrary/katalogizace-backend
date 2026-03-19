from fastapi.testclient import TestClient


def create_batch(client: TestClient, admin_auth_headers, name: str = "batch"):
    create_batch_response = client.post(
        "/batches/",
        headers=admin_auth_headers,
        json={"name": name, "description": "The test batch for tests"},
    )

    assert create_batch_response.status_code == 201
    return create_batch_response.json()


def set_user_batch_permissions(
    client: TestClient,
    admin_auth_headers,
    non_admin_user_headers,
    batch_permissions: list[dict],
):
    user_response = client.get("/users/current-user", headers=non_admin_user_headers)
    assert user_response.status_code == 200
    user_id = user_response.json()["id"]

    update_permissions_response = client.patch(
        f"/admin/users/{user_id}",
        headers=admin_auth_headers,
        json={"batch_permissions": batch_permissions},
    )
    assert update_permissions_response.status_code == 200


def test_create_batch_admin(client: TestClient, admin_auth_headers):

    create_batch_response = client.post(
        "/batches/",
        headers=admin_auth_headers,
        json={"name": "BATCH TEST", "description": "The test batch for tests"},
    )

    assert create_batch_response.status_code == 201


def test_create_batch_not_admin(client: TestClient, non_admin_user_headers):
    create_batch_response = client.post(
        "/batches/",
        headers=non_admin_user_headers,
        json={
            "name": "BATCH FAIL",
            "description": "the creation of this batch should fail",
        },
    )

    assert create_batch_response.status_code == 403


def test_get_batches_admin(
    client: TestClient, admin_auth_headers, non_admin_user_headers
):
    create_batch(client, admin_auth_headers, "test1")
    create_batch(client, admin_auth_headers, "test2")
    create_batch(client, admin_auth_headers, "test3")

    get_batches_response = client.get("/batches/", headers=non_admin_user_headers)
    assert get_batches_response.status_code == 200
    response_dict = get_batches_response.json()

    assert response_dict["batches"] is not None
    assert response_dict["total"] == 3
    assert response_dict["page"] == 1
    assert response_dict["page_size"] == 20
    assert all(
        isinstance(batch["num_books"], int) for batch in response_dict["batches"]
    )


def test_get_batches_admin_multiple_pages(
    client: TestClient, admin_auth_headers, non_admin_user_headers
):
    for i in range(40):
        create_batch(client, admin_auth_headers, f"test{i}")
    page = 3
    page_size = 10

    get_batches_response = client.get(
        "/batches/",
        headers=non_admin_user_headers,
        params={"page": page, "page_size": page_size},
    )
    assert get_batches_response.status_code == 200
    response_dict = get_batches_response.json()

    assert response_dict["batches"] is not None
    assert response_dict["total"] == 40
    assert response_dict["page"] == page
    assert response_dict["page_size"] == page_size
    assert len(response_dict["batches"]) == page_size


def test_get_batches_returns_only_readable_batches_for_user(
    client: TestClient, admin_auth_headers, non_admin_user_headers
):
    readable_batch = create_batch(client, admin_auth_headers, "readable")
    write_only_batch = create_batch(client, admin_auth_headers, "write-only")
    no_access_batch = create_batch(client, admin_auth_headers, "no-access")

    set_user_batch_permissions(
        client,
        admin_auth_headers,
        non_admin_user_headers,
        [
            {
                "batch_id": readable_batch["batch_id"],
                "permissions": ["read"],
            },
            {
                "batch_id": write_only_batch["batch_id"],
                "permissions": ["write"],
            },
            {
                "batch_id": no_access_batch["batch_id"],
                "permissions": [],
            },
        ],
    )

    get_batches_response = client.get("/batches/", headers=non_admin_user_headers)
    assert get_batches_response.status_code == 200
    payload = get_batches_response.json()
    returned_batch_ids = [batch["batch_id"] for batch in payload["batches"]]

    assert payload["total"] == 1
    assert returned_batch_ids == [readable_batch["batch_id"]]


def test_update_batch_requires_write_permission(
    client: TestClient, admin_auth_headers, non_admin_user_headers
):
    editable_batch = create_batch(client, admin_auth_headers, "editable")
    read_only_batch = create_batch(client, admin_auth_headers, "read-only")

    set_user_batch_permissions(
        client,
        admin_auth_headers,
        non_admin_user_headers,
        [
            {
                "batch_id": editable_batch["batch_id"],
                "permissions": ["write"],
            },
            {
                "batch_id": read_only_batch["batch_id"],
                "permissions": ["read"],
            },
        ],
    )

    can_update_response = client.patch(
        f"/batches/{editable_batch['batch_id']}",
        headers=non_admin_user_headers,
        json={
            "name": "edited-name",
            "description": "edited-description",
            "state": "created",
        },
    )
    assert can_update_response.status_code == 200
    assert can_update_response.json()["name"] == "edited-name"

    forbidden_update_response = client.patch(
        f"/batches/{read_only_batch['batch_id']}",
        headers=non_admin_user_headers,
        json={
            "name": "should-fail",
            "description": "should-fail",
            "state": "created",
        },
    )
    assert forbidden_update_response.status_code == 403
    assert forbidden_update_response.json()["detail"] == "Operation not permitted"


def test_delete_batch_requires_delete_permission(
    client: TestClient, admin_auth_headers, non_admin_user_headers
):
    deletable_batch = create_batch(client, admin_auth_headers, "deletable")
    write_only_batch = create_batch(client, admin_auth_headers, "write-only")

    set_user_batch_permissions(
        client,
        admin_auth_headers,
        non_admin_user_headers,
        [
            {
                "batch_id": deletable_batch["batch_id"],
                "permissions": ["delete"],
            },
            {
                "batch_id": write_only_batch["batch_id"],
                "permissions": ["write"],
            },
        ],
    )

    can_delete_response = client.delete(
        f"/batches/{deletable_batch['batch_id']}",
        headers=non_admin_user_headers,
    )
    assert can_delete_response.status_code == 200
    assert can_delete_response.json() is True

    forbidden_delete_response = client.delete(
        f"/batches/{write_only_batch['batch_id']}",
        headers=non_admin_user_headers,
    )
    assert forbidden_delete_response.status_code == 403
    assert forbidden_delete_response.json()["detail"] == "Operation not permitted"
