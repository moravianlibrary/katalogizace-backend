from fastapi.testclient import TestClient
from sqlalchemy.orm import query


def test_get_books_empty(client: TestClient, auth_headers):
    response = client.get("/books/", headers=auth_headers())
    assert response.status_code == 200
    response_dict = response.json()
    assert response_dict["books"] == []
    assert response_dict["total"] == 0
    assert response_dict["page"] == 1


def test_create_book(client: TestClient, user_with_write_auth_headers):
    # 1. create batch

    create_batch_response = client.post(
        "/batches/",
        headers=user_with_write_auth_headers,
        json={"name": "test batch", "description": "funky books"},
    )
    assert create_batch_response.status_code == 201

    create_batch_response_dict = create_batch_response.json()
    assert create_batch_response_dict["name"] == "test batch"
    assert create_batch_response_dict["description"] == "funky books"
    assert create_batch_response_dict["state"] == "created"

    # 2. create book
    create_book_response = client.post(
        "/books/",
        headers=user_with_write_auth_headers,
        params={"batch_id": create_batch_response_dict["batch_id"]},
    )

    assert create_book_response.status_code == 201
    create_book_response_dict = create_book_response.json()
    assert create_book_response_dict["process_state"] == "created"
    assert create_book_response_dict["record_state"] == "new"
