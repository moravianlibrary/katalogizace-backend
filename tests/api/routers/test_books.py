from fastapi.testclient import TestClient
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.api.auth_operations import get_current_user
from app.api.main import app
from app.core.dependencies import get_db
from app.domain.enums.sort import SortOrder, TimestampSortField
from app.domain.enums.user import UserRole
from app.domain.enums.workflow import ProcessState, RecordState
from app.exceptions import ImageIDNotFoundInBook, ImageTooLargeError
from app.schemas.user.user import UserInfo
from app.services.batch_service import BatchService
from app.services.book_service import BookService
from app.services.image_service import ImageService


def test_get_books_empty(client: TestClient, user_with_write_auth_headers):
    create_batch_response = client.post(
        "/batches/",
        headers=user_with_write_auth_headers,
        json={"name": "batch for empty books", "description": "empty"},
    )
    assert create_batch_response.status_code == 201
    batch_id = create_batch_response.json()["batch_id"]

    response = client.get(
        "/books/",
        headers=user_with_write_auth_headers,
        params={"batch_id": batch_id},
    )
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


def make_book_record_info(*, book_id: int, batch_id: int) -> dict:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    return {
        "book_id": book_id,
        "batch_id": batch_id,
        "created_at": now.isoformat(),
        "modified_at": now.isoformat(),
        "title": "Mock title",
        "author": "Mock author",
        "year_of_publishing": 1901,
        "process_state": ProcessState.CREATED.value,
        "record_state": RecordState.NEW.value,
        "images": [],
        "hatchet_workflow_id": None,
        "error_message": None,
    }


def make_book_create_response(*, book_id: int, batch_id: int) -> dict:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    return {
        "book_id": book_id,
        "batch_id": batch_id,
        "created_at": now.isoformat(),
        "process_state": ProcessState.CREATED.value,
        "record_state": RecordState.NEW.value,
    }


def make_book_upload_response(*, book_id: int, batch_id: int) -> dict:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    return {
        "book_id": book_id,
        "batch_id": batch_id,
        "created_at": now.isoformat(),
        "process_state": ProcessState.SCHEDULED.value,
        "record_state": RecordState.NEW.value,
        "hatchet_workflow_id": "wf-123",
        "images": [],
    }


@pytest.fixture
def mocked_book_router():
    book_service = AsyncMock(spec=BookService)
    batch_service = AsyncMock(spec=BatchService)
    image_service = AsyncMock(spec=ImageService)
    db = AsyncMock()
    fake_user = UserInfo(
        id=1,
        email="mock@example.com",
        full_name="Mock User",
        role=UserRole.ADMIN,
    )

    book_service.s3_storage_client = MagicMock()
    book_service.get_batch_id_for_book.return_value = 1

    async def override_current_user():
        return fake_user

    async def override_get_db():
        return db

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[BookService] = lambda: book_service
    app.dependency_overrides[BatchService] = lambda: batch_service
    app.dependency_overrides[ImageService] = lambda: image_service
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client, book_service, batch_service, image_service, db

    app.dependency_overrides.clear()


def test_list_books_uses_filters_and_returns_paginated_data(mocked_book_router):
    client, book_service, _, _, _ = mocked_book_router
    book_service.get_books_paginated.return_value = (
        [make_book_record_info(book_id=11, batch_id=7)],
        1,
        False,
        False,
    )

    response = client.get(
        "/books/",
        params={
            "page": 2,
            "page_size": 5,
            "process_state": ProcessState.CREATED.value,
            "record_state": RecordState.NEW.value,
            "batch_id": 7,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["page"] == 2
    assert body["page_size"] == 5
    assert len(body["books"]) == 1
    assert body["books"][0]["book_id"] == 11

    book_service.get_books_paginated.assert_awaited_once_with(
        page=2,
        page_size=5,
        process_state=ProcessState.CREATED,
        record_state=RecordState.NEW,
        batch_id=7,
        search_query=None,
        sort_by=TimestampSortField.CREATED_AT,
        sort_order=SortOrder.DESC,
    )


def test_create_book_record_delegates_to_services(mocked_book_router):
    client, book_service, batch_service, _, _ = mocked_book_router
    book_service.create_book.return_value = make_book_create_response(
        book_id=31, batch_id=4
    )

    response = client.post("/books/", params={"batch_id": 4})

    assert response.status_code == 201
    assert response.json()["book_id"] == 31
    book_service.create_book.assert_awaited_once_with(
        4, batch_service, created_by="mock@example.com"
    )


def test_start_book_workflow_returns_accepted(mocked_book_router):
    client, book_service, _, _, _ = mocked_book_router
    book_service.start_book_workflow.return_value = make_book_upload_response(
        book_id=9, batch_id=3
    )

    response = client.post("/books/9/workflow")

    assert response.status_code == 202
    assert response.json()["hatchet_workflow_id"] == "wf-123"
    book_service.start_book_workflow.assert_awaited_once_with(9, crop=False)


def test_delete_book_record_returns_success_message(mocked_book_router):
    client, book_service, _, _, _ = mocked_book_router
    book_service.delete_book.return_value = True

    response = client.delete("/books/42")

    assert response.status_code == 200
    assert response.json() == {"result": "Book 42 deleted successfully"}
    book_service.delete_book.assert_awaited_once_with(42)


def test_delete_book_image_returns_404_when_image_not_in_book(mocked_book_router):
    client, book_service, _, image_service, _ = mocked_book_router
    book_service.delete_book_image.side_effect = ImageIDNotFoundInBook(12, 999)

    response = client.delete("/books/12/999")

    assert response.status_code == 404
    assert (
        response.json()["detail"]
        == "Image with ID 999 does not belong to book with ID 12"
    )
    book_service.delete_book_image.assert_awaited_once_with(12, 999, image_service)


def test_upload_book_images_commits_transaction_on_success(mocked_book_router):
    client, book_service, batch_service, image_service, db = mocked_book_router
    book_service.create_book.return_value = SimpleNamespace(book_id=501)
    book_service.upload_book_image.side_effect = [
        SimpleNamespace(image_id=701),
        SimpleNamespace(image_id=702),
    ]
    book_service.start_book_workflow.return_value = make_book_upload_response(
        book_id=501, batch_id=8
    )

    response = client.post(
        "/books/images",
        params={"batch_id": 8},
        files=[
            ("image_files", ("front.jpg", b"front-bytes", "image/jpeg")),
            ("image_files", ("back.jpg", b"back-bytes", "image/jpeg")),
        ],
    )

    assert response.status_code == 202
    assert response.json()["book_id"] == 501
    book_service.create_book.assert_awaited_once_with(
        8, batch_service, created_by="mock@example.com", auto_commit=False
    )
    assert book_service.upload_book_image.await_count == 2
    db.commit.assert_awaited_once()
    db.rollback.assert_not_awaited()
    book_service.start_book_workflow.assert_awaited_once_with(501, crop=False)
    book_service.s3_storage_client.delete_book_image.assert_not_called()

    first_upload_call = book_service.upload_book_image.await_args_list[0]
    assert first_upload_call.args[0] == 501
    assert first_upload_call.args[2] is image_service
    assert first_upload_call.args[3] is db
    assert first_upload_call.kwargs["auto_commit"] is False


def test_upload_book_images_rolls_back_and_cleans_up_if_upload_fails(
    mocked_book_router,
):
    client, book_service, batch_service, image_service, db = mocked_book_router
    book_service.create_book.return_value = SimpleNamespace(book_id=502)
    book_service.upload_book_image.side_effect = [
        SimpleNamespace(image_id=901),
        RuntimeError("upload failed"),
    ]

    with pytest.raises(RuntimeError, match="upload failed"):
        client.post(
            "/books/images",
            params={"batch_id": 9},
            files=[
                ("image_files", ("front.jpg", b"front-bytes", "image/jpeg")),
                ("image_files", ("back.jpg", b"back-bytes", "image/jpeg")),
            ],
        )

    book_service.create_book.assert_awaited_once_with(
        9, batch_service, created_by="mock@example.com", auto_commit=False
    )
    assert book_service.upload_book_image.await_count == 2
    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()
    book_service.s3_storage_client.delete_book_image.assert_called_once_with(502, "901")
    book_service.start_book_workflow.assert_not_awaited()

    failed_upload_call = book_service.upload_book_image.await_args_list[1]
    assert failed_upload_call.args[0] == 502
    assert failed_upload_call.args[2] is image_service
    assert failed_upload_call.args[3] is db


def test_upload_book_image_returns_413_on_oversized_payload(mocked_book_router):
    client, book_service, _, _, _ = mocked_book_router
    book_service.upload_book_image.side_effect = ImageTooLargeError(
        filename="big.jpg",
        size=11,
        max_size=10,
    )

    response = client.post(
        "/books/12/image",
        files=[("image_file", ("big.jpg", b"content", "image/jpeg"))],
    )

    assert response.status_code == 413
    assert "exceeds max allowed" in response.json()["detail"]


def test_upload_book_images_rejects_more_than_ten_files(mocked_book_router):
    client, book_service, _, _, _ = mocked_book_router

    files = [
        ("image_files", (f"img-{i}.jpg", b"content", "image/jpeg")) for i in range(11)
    ]

    response = client.post(
        "/books/images",
        params={"batch_id": 8},
        files=files,
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "A maximum of 10 images is allowed per request"
    book_service.create_book.assert_not_awaited()
    book_service.upload_book_image.assert_not_awaited()
