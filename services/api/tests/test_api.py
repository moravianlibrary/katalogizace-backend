from fastapi.testclient import TestClient


def test_health_endpoint():
    """
    Test the /health endpoint returns healthy status.
    """
    from app.main import app

    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "healthy"
    assert data["service"] == "katalogizace-api"
    assert "version" in data


# def test_get_book_status_endpoint(test_client):
#     """
#     Test the /books/{book_id}/status endpoint returns book status.
#     """

#     # add a sample book record to the mock database
#     response = test_client.post(
#         "/books/upload", files={"file": ("test.png", b"fake_image_data")}
#     )
#     assert response.status_code == 200
#     assert response.json()["book_id"] is not None

#     book_id = response.json()["book_id"]
#     response = test_client.get(f"/books/{book_id}/status")

#     assert response.status_code == 200
#     data = response.json()
#     assert data["book_id"] == book_id
#     assert "state" in data
#     assert "created_at" in data
#     assert "modified_at" in data


# def test_list_books_endpoint(test_client):
#     """
#     Test the /books endpoint returns paginated list of books.
#     """

#     response = test_client.get("/books")

#     assert response.status_code == 200
#     data = response.json()
#     assert "books" in data
#     assert isinstance(data["books"], list)
#     assert "total" in data
#     assert "page" in data
#     assert "page_size" in data
#     assert "has_next" in data
#     assert "has_prev" in data
