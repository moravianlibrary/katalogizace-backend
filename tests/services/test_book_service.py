import io
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
from botocore.exceptions import ClientError
from starlette.datastructures import UploadFile

from app.domain.enums.image import ImageCategory
from app.domain.enums.sort import SortOrder, TimestampSortField
from app.domain.enums.workflow import ProcessState, RecordState
from app.exceptions import (
    BatchNotFoundError,
    BookDeletionError,
    BookNoImagesError,
    BookNotFoundError,
    BookProcessingIncompleteError,
    CandidateNotFoundError,
    InvalidImageContentError,
    ImageDownloadError,
    ImageIDNotFoundInBook,
    ImageNotFoundError,
    ImageTooLargeError,
    UnsupportedImageMediaTypeError,
)
from app.schemas.workflow.provenance import Step, StepKind
from app.services.book_service import BookService, common_settings


def make_book(
    *,
    book_id: int = 1,
    batch_id: int = 2,
    process_state: ProcessState = ProcessState.CREATED,
    record_state: RecordState = RecordState.NEW,
    images_bucket: str | None = None,
    images: list[object] | None = None,
    warnings: list[str] | None = None,
    provenance: dict | None = None,
    hatchet_workflow_id: str | None = None,
    error_message: str | None = None,
    title: str | None = None,
    author: str | None = None,
    year_of_publishing: int | None = None,
    created_by: str | None = "owner@example.com",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=book_id,
        batch_id=batch_id,
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        modified_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
        title=title,
        author=author,
        year_of_publishing=year_of_publishing,
        created_by=created_by,
        process_state=process_state,
        record_state=record_state,
        images=images or [],
        warnings=[SimpleNamespace(warning=warning) for warning in (warnings or [])],
        hatchet_workflow_id=hatchet_workflow_id,
        error_message=error_message,
        extracted_MARC_record=None,
        images_bucket=images_bucket or common_settings.book_images_bucket,
        existing_MARC_records=[],
        last_edited_record=None,
        provenance=provenance or {},
    )


def make_upload_file(data: bytes, filename: str, content_type: str) -> UploadFile:
    return UploadFile(filename=filename, file=io.BytesIO(data), headers={"content-type": content_type})


@pytest.fixture
def repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def warning_repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def image_service() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def s3_client() -> MagicMock:
    return MagicMock()


@pytest.fixture
def presign_s3_client() -> MagicMock:
    return MagicMock()


@pytest.fixture
def service(
    repo: AsyncMock,
    warning_repo: AsyncMock,
    s3_client: MagicMock,
    presign_s3_client: MagicMock,
    image_service: AsyncMock,
) -> BookService:
    return BookService(
        book_repository=repo,
        warning_repository=warning_repo,
        s3_storage_client=s3_client,
        image_service=image_service,
        presign_s3_storage_client=presign_s3_client,
    )


@pytest.fixture
def batch_service() -> AsyncMock:
    return AsyncMock()


@pytest.mark.asyncio
async def test_get_books_paginated_returns_book_infos_and_pagination_flags(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_books_paginated.return_value = (
        [
            make_book(book_id=10),
            make_book(book_id=11),
        ],
        3,
    )

    books, total, has_next, has_prev = await service.get_books_paginated(
        page=2,
        page_size=1,
        process_state=ProcessState.CREATED,
        record_state=RecordState.NEW,
        batch_id=99,
    )

    assert total == 3
    assert has_next is True
    assert has_prev is True
    assert [book.book_id for book in books] == [10, 11]
    repo.get_books_paginated.assert_awaited_once_with(
        2,
        1,
        batch_id=99,
        process_state=ProcessState.CREATED,
        record_state=RecordState.NEW,
        search_query=None,
        sort_by=TimestampSortField.CREATED_AT,
        sort_order=SortOrder.DESC,
    )


@pytest.mark.asyncio
async def test_get_book_by_id_returns_none_when_missing(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = None

    book = await service.get_book_by_id(495734)

    assert book is None


@pytest.mark.asyncio
async def test_create_book_raises_when_batch_missing(
    service: BookService, batch_service: AsyncMock
) -> None:
    batch_service.get_batch_by_id.return_value = None

    with pytest.raises(BatchNotFoundError):
        await service.create_book(7, batch_service)


@pytest.mark.asyncio
async def test_create_book_uses_repository_and_returns_book_record(
    service: BookService, repo: AsyncMock, batch_service: AsyncMock
) -> None:
    batch_service.get_batch_by_id.return_value = SimpleNamespace(id=5)
    repo.create_book.return_value = make_book(book_id=123, batch_id=5)

    created = await service.create_book(5, batch_service, auto_commit=False)

    assert created.book_id == 123
    assert created.batch_id == 5
    repo.create_book.assert_awaited_once_with(
        batch_id=5,
        created_by=None,
        images_bucket=common_settings.book_images_bucket,
        auto_commit=False,
    )


@pytest.mark.asyncio
async def test_upload_book_image_presigned_uses_configured_size_limit(
    service: BookService,
    repo: AsyncMock,
    image_service: AsyncMock,
    presign_s3_client: MagicMock,
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=501)
    image_service.create_book_image.return_value = SimpleNamespace(image_id=42)
    presign_s3_client.post_signed_url.return_value = {
        "url": "https://storage.example/images",
        "fields": {"key": "501/raw/42.jpg"},
    }
    db = AsyncMock()

    with patch("app.services.book_service.common_settings.max_image_upload_bytes", 12345):
        response = await service.upload_book_image_presigned(
            501,
            image_service,
            db,
            ttl_seconds=60,
        )

    presign_s3_client.post_signed_url.assert_called_once_with(
        "501/raw/42.jpg",
        ttl_seconds=60,
        max_content_length=12345,
    )
    assert response.max_upload_bytes == 12345
    assert response.expires_in_seconds == 60
    image_service.commit_images.assert_awaited_once()


@pytest.mark.asyncio
async def test_upload_book_image_rejects_oversized_payload(
    service: BookService, repo: AsyncMock, image_service: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=501)
    upload = make_upload_file(
        data=b"a" * 11,
        filename="oversized.jpg",
        content_type="image/jpeg",
    )
    db = AsyncMock()

    with patch("app.services.book_service.common_settings.max_image_upload_bytes", 10):
        with pytest.raises(ImageTooLargeError):
            await service.upload_book_image(501, upload, image_service, db)

    image_service.create_book_image.assert_not_awaited()
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_upload_book_image_rejects_unsupported_media_type(
    service: BookService, repo: AsyncMock, image_service: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=502)
    upload = make_upload_file(
        data=b"not-used",
        filename="image.gif",
        content_type="image/gif",
    )
    db = AsyncMock()

    with pytest.raises(UnsupportedImageMediaTypeError):
        await service.upload_book_image(502, upload, image_service, db)

    image_service.create_book_image.assert_not_awaited()
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_upload_book_image_rejects_empty_payload(
    service: BookService, repo: AsyncMock, image_service: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=503)
    upload = make_upload_file(
        data=b"",
        filename="empty.jpg",
        content_type="image/jpeg",
    )
    db = AsyncMock()

    with pytest.raises(InvalidImageContentError):
        await service.upload_book_image(503, upload, image_service, db)

    image_service.create_book_image.assert_not_awaited()
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_upload_book_image_rejects_invalid_image_payload(
    service: BookService, repo: AsyncMock, image_service: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=504)
    upload = make_upload_file(
        data=b"this-is-not-a-real-image",
        filename="broken.jpg",
        content_type="image/jpeg",
    )
    db = AsyncMock()

    with pytest.raises(InvalidImageContentError):
        await service.upload_book_image(504, upload, image_service, db)

    db.rollback.assert_awaited_once()
    image_service.create_book_image.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_book_process_state_returns_transformed_book(
    service: BookService, repo: AsyncMock
) -> None:
    repo.update_book_process_state.return_value = make_book(
        book_id=8,
        process_state=ProcessState.FAILED,
        error_message="boom",
    )

    updated = await service.update_book_process_state(8, ProcessState.FAILED, "boom")

    assert updated is not None
    assert updated.book_id == 8
    assert updated.process_state == ProcessState.FAILED
    assert updated.error_message == "boom"


@pytest.mark.asyncio
async def test_start_book_workflow_raises_when_no_images_are_available(
    service: BookService, repo: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=15, images_bucket="images")
    s3_client.list_book_images.return_value = []

    with pytest.raises(BookNoImagesError):
        await service.start_book_workflow(15)


@pytest.mark.asyncio
async def test_start_book_workflow_schedules_book_and_persists_workflow_id(
    service: BookService, repo: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=21, batch_id=4)
    s3_client.list_book_images.return_value = ["21/raw/1.jpg"]
    update_workflow = AsyncMock()

    with (
        patch.object(service, "update_hatchet_workflow_id", update_workflow),
        patch.dict(
            "sys.modules",
            {
                "app.workflows.books.book_workflow": SimpleNamespace(
                    book_workflow=SimpleNamespace(
                        run_no_wait=MagicMock(
                            return_value=SimpleNamespace(workflow_run_id="wf-321")
                        )
                    )
                )
            },
        ),
    ):
        response = await service.start_book_workflow(21)

    assert response.book_id == 21
    assert response.process_state == ProcessState.SCHEDULED
    assert response.hatchet_workflow_id == "wf-321"
    update_workflow.assert_awaited_once_with(21, "wf-321", ProcessState.SCHEDULED)


@pytest.mark.asyncio
async def test_get_candidate_provenance_returns_steps_for_completed_book(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=30,
        process_state=ProcessState.COMPLETED,
        provenance={
            "245_a": [
                {"kind": StepKind.EXTRACTION.value, "description": "extraction output"}
            ]
        },
    )

    response = await service.get_candidate_provenance(30, "245_a")

    assert response.book_id == 30
    assert response.candidate_id == "245_a"
    assert response.provenance == [
        Step(kind=StepKind.EXTRACTION, description="extraction output")
    ]


@pytest.mark.asyncio
async def test_get_candidate_provenance_raises_when_processing_not_complete(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=30,
        process_state=ProcessState.IN_PROGRESS,
    )

    with pytest.raises(BookProcessingIncompleteError):
        await service.get_candidate_provenance(30, "245_a")


@pytest.mark.asyncio
async def test_get_candidate_provenance_raises_when_candidate_missing(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=30,
        process_state=ProcessState.READY,
        provenance={},
    )

    with pytest.raises(CandidateNotFoundError):
        await service.get_candidate_provenance(30, "245_a")


@pytest.mark.asyncio
async def test_get_book_result_returns_batch_name_for_completed_book(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=41,
        batch_id=9,
        process_state=ProcessState.READY,
        title="Title",
        author="Author",
    )
    repo.get_batch_name_for_book.return_value = "Batch 9"

    result = await service.get_book_result(41)

    assert result.book_id == 41
    assert result.batch_name == "Batch 9"
    assert result.title == "Title"


@pytest.mark.asyncio
async def test_delete_book_removes_object_storage_payload_after_repository_delete(
    service: BookService, repo: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=51)
    repo.delete_book.return_value = True

    deleted = await service.delete_book(51)

    assert deleted is True
    s3_client.delete_book_images.assert_called_once_with(51)


@pytest.mark.asyncio
async def test_delete_book_raises_when_repository_delete_fails(
    service: BookService, repo: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=52)
    repo.delete_book.return_value = False

    with pytest.raises(BookDeletionError):
        await service.delete_book(52)

    s3_client.delete_book_images.assert_not_called()


@pytest.mark.asyncio
async def test_submit_book_revision_returns_response_from_refetched_book(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_book_by_id.side_effect = [
        make_book(
            book_id=91,
            batch_id=2,
            process_state=ProcessState.CREATED,
            record_state=RecordState.NEW,
            hatchet_workflow_id=None,
        ),
        make_book(
            book_id=91,
            batch_id=3,
            process_state=ProcessState.READY,
            record_state=RecordState.EDITED,
            hatchet_workflow_id="wf-91",
        ),
    ]
    repo.update_book_revision.return_value = True
    revised_record = {"245": {"a": "Updated title"}}

    response = await service.submit_book_revision(91, revised_record)

    assert response.book_id == 91
    assert response.batch_id == 3
    assert response.process_state == ProcessState.READY
    assert response.record_state == RecordState.EDITED
    assert response.hatchet_workflow_id == "wf-91"
    repo.update_book_revision.assert_awaited_once_with(91, revised_record)
    repo.get_book_by_id.assert_has_awaits([call(91), call(91)])


@pytest.mark.asyncio
async def test_submit_book_revision_raises_when_refetched_book_missing(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_book_by_id.side_effect = [
        make_book(book_id=92),
        None,
    ]
    repo.update_book_revision.return_value = True

    with pytest.raises(BookNotFoundError):
        await service.submit_book_revision(92, {"245": {"a": "Updated title"}})

    repo.update_book_revision.assert_awaited_once_with(92, {"245": {"a": "Updated title"}})
    repo.get_book_by_id.assert_has_awaits([call(92), call(92)])


@pytest.mark.asyncio
async def test_delete_book_image_raises_when_image_does_not_belong_to_book(
    service: BookService, repo: AsyncMock, image_service: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=53,
        images=[SimpleNamespace(id=10, page_categories=[])],
    )

    with pytest.raises(ImageIDNotFoundInBook):
        await service.delete_book_image(53, 99, image_service)

    s3_client.delete_book_image.assert_not_called()
    image_service.delete_book_image.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_book_image_deletes_when_image_belongs_to_book(
    service: BookService, repo: AsyncMock, image_service: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=54,
        images=[SimpleNamespace(id=11, page_categories=[])],
    )
    image_service.delete_book_image.return_value = True

    response = await service.delete_book_image(54, 11, image_service)

    assert response.book_id == 54
    assert response.image_id == 11
    assert response.deleted is True
    s3_client.delete_book_image.assert_called_once_with(54, "11")
    image_service.delete_book_image.assert_awaited_once_with(11)


@pytest.mark.asyncio
async def test_update_book_metadata_flattens_bibliography_fields(
    service: BookService, repo: AsyncMock
) -> None:
    repo.update_book_extracted_metadata.return_value = make_book(
        book_id=61,
        title="The Title",
        author="Alice, Bob",
        year_of_publishing=1899,
    )

    updated = await service.update_book_metadata(
        61,
        title="The Title",
        authors=["Alice", "Bob"],
        year_of_publishing=1899
        
    )

    assert updated is not None
    assert updated.author == "Alice, Bob"
    assert updated.year_of_publishing == 1899
    repo.update_book_extracted_metadata.assert_awaited_once_with(
        61,
        "The Title",
        "Alice, Bob",
        1899,
    )


@pytest.mark.asyncio
async def test_get_book_image_uses_fiducial_prefix_for_fiducial_pages(
    service: BookService,
    repo: AsyncMock,
    image_service: AsyncMock,
    s3_client: MagicMock,
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=71,
        images=[SimpleNamespace(id=9, page_categories=[ImageCategory.FIDUCIAL])],
    )
    image_service.get_image_by_id.return_value = SimpleNamespace(
        image_id=9,
        page_categories=[ImageCategory.FIDUCIAL],
    )
    s3_client.download_file.return_value = b"jpeg-bytes"

    response = await service.get_book_image(71, 9, thumbnail=False)

    assert response.media_type == "image/jpeg"
    s3_client.download_file.assert_called_once_with("71/fiducial/9.jpg")


@pytest.mark.asyncio
async def test_get_book_image_raises_when_image_lookup_fails(
    service: BookService, repo: AsyncMock, image_service: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=72,
        images=[SimpleNamespace(id=99, page_categories=[])],
    )
    image_service.get_image_by_id.return_value = None

    with pytest.raises(ImageNotFoundError):
        await service.get_book_image(72, 99, thumbnail=False)


@pytest.mark.asyncio
async def test_get_book_image_raises_not_found_when_storage_returns_none(
    service: BookService, repo: AsyncMock, image_service: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=720,
        images=[SimpleNamespace(id=99, page_categories=[])],
    )
    image_service.get_image_by_id.return_value = SimpleNamespace(
        image_id=99,
        page_categories=[],
    )
    s3_client.download_file.return_value = None

    with pytest.raises(ImageNotFoundError):
        await service.get_book_image(720, 99, thumbnail=False)


@pytest.mark.asyncio
async def test_get_book_image_raises_download_error_for_storage_client_errors(
    service: BookService, repo: AsyncMock, image_service: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=721,
        images=[SimpleNamespace(id=7, page_categories=[])],
    )
    image_service.get_image_by_id.return_value = SimpleNamespace(
        image_id=7,
        page_categories=[],
    )
    s3_client.download_file.side_effect = ClientError(
        error_response={"Error": {"Code": "AccessDenied", "Message": "denied"}},
        operation_name="GetObject",
    )

    with pytest.raises(ImageDownloadError):
        await service.get_book_image(721, 7, thumbnail=False)


@pytest.mark.asyncio
async def test_get_book_image_raises_download_error_for_unexpected_storage_failures(
    service: BookService, repo: AsyncMock, image_service: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=722,
        images=[SimpleNamespace(id=8, page_categories=[])],
    )
    image_service.get_image_by_id.return_value = SimpleNamespace(
        image_id=8,
        page_categories=[],
    )
    s3_client.download_file.side_effect = RuntimeError("network down")

    with pytest.raises(ImageDownloadError):
        await service.get_book_image(722, 8, thumbnail=False)


@pytest.mark.asyncio
async def test_get_book_image_raises_when_image_not_in_requested_book(
    service: BookService, repo: AsyncMock, image_service: AsyncMock, s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=73,
        images=[SimpleNamespace(id=8, page_categories=[])],
    )

    with pytest.raises(ImageIDNotFoundInBook):
        await service.get_book_image(73, 99, thumbnail=False)

    image_service.get_image_by_id.assert_not_awaited()
    s3_client.download_file.assert_not_called()


@pytest.mark.asyncio
async def test_get_book_image_url_raises_when_image_not_in_requested_book(
    repo: AsyncMock, warning_repo: AsyncMock, image_service: AsyncMock, s3_client: MagicMock
) -> None:
    presign_client = MagicMock()
    service = BookService(
        book_repository=repo,
        warning_repository=warning_repo,
        s3_storage_client=s3_client,
        image_service=image_service,
        presign_s3_storage_client=presign_client,
    )
    repo.get_book_by_id.return_value = make_book(
        book_id=74,
        images=[SimpleNamespace(id=5, page_categories=[])],
    )

    with pytest.raises(ImageIDNotFoundInBook):
        await service.get_book_image_url(74, 999, thumbnail=False)

    image_service.get_image_by_id.assert_not_awaited()
    presign_client.get_signed_url.assert_not_called()


@pytest.mark.asyncio
async def test_get_book_image_url_returns_url_and_expiration_seconds(
    repo: AsyncMock, warning_repo: AsyncMock, image_service: AsyncMock, s3_client: MagicMock
) -> None:
    presign_client = MagicMock()
    presign_client.get_signed_url.return_value = "https://signed.example/img.jpg"
    service = BookService(
        book_repository=repo,
        warning_repository=warning_repo,
        s3_storage_client=s3_client,
        image_service=image_service,
        presign_s3_storage_client=presign_client,
    )
    repo.get_book_by_id.return_value = make_book(
        book_id=75,
        images=[SimpleNamespace(id=5, page_categories=[])],
    )
    image_service.get_image_by_id.return_value = SimpleNamespace(
        image_id=5,
        page_categories=[],
    )

    response = await service.get_book_image_url(
        75, 5, thumbnail=True, expiration_seconds=45
    )

    assert response.url == "https://signed.example/img.jpg"
    assert response.expiration_seconds == 45
    presign_client.get_signed_url.assert_called_once_with("75/thumbnails/5.jpg", 45)


@pytest.mark.asyncio
async def test_get_book_image_url_raises_when_presign_client_returns_no_url(
    service: BookService, repo: AsyncMock, image_service: AsyncMock, presign_s3_client: MagicMock
) -> None:
    repo.get_book_by_id.return_value = make_book(
        book_id=76,
        images=[SimpleNamespace(id=5, page_categories=[])],
    )
    image_service.get_image_by_id.return_value = SimpleNamespace(
        image_id=5,
        page_categories=[],
    )
    presign_s3_client.get_signed_url.return_value = None

    with pytest.raises(ImageDownloadError, match="Could not get a url to the image"):
        await service.get_book_image_url(76, 5, thumbnail=False)


@pytest.mark.asyncio
async def test_add_and_remove_book_warning_delegate_to_warning_repository(
    service: BookService, repo: AsyncMock, warning_repo: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = make_book(book_id=81)

    await service.add_book_warning(81, "Needs review")
    await service.remove_book_warning(81, 3)

    warning_repo.create_warning.assert_awaited_once_with(81, "Needs review")
    warning_repo.delete_warning.assert_awaited_once_with(81, 3)


@pytest.mark.asyncio
async def test_get_book_warnings_raises_when_book_missing(
    service: BookService, repo: AsyncMock
) -> None:
    repo.get_book_by_id.return_value = None

    with pytest.raises(BookNotFoundError):
        await service.get_book_warnings(404)
