from datetime import datetime, timezone

import pytest

from app.models.batch import Batch
from app.models.book import Book
from app.models.user import User
from app.domain.enums.sort import SortOrder, TimestampSortField
from tests.test_db import AsyncSessionAdapter, TestingSessionLocal, reset_database
from typing import Generator, Any
from app.repositories.book_repository import BookRepository
from app.domain.enums.workflow import ProcessState, RecordState
from app.schemas.MARC.records import ExistingMARCRecord
from app.schemas.workflow.provenance import Step, StepKind


@pytest.fixture
def book_repository() -> Generator[BookRepository, Any, Any]:
    reset_database()
    session = TestingSessionLocal()
    adapter = AsyncSessionAdapter(session)
    repo = BookRepository(db=adapter)
    try:
        yield repo
    finally:
        session.close()


async def create_book(
    book_repository: BookRepository, batch_id: int, images_bucket: str = "images"
):
    session = TestingSessionLocal()
    try:
        batch = session.get(Batch, batch_id)
        created_by = batch.created_by if batch else None
    finally:
        session.close()
    created_book = await book_repository.create_book(
        batch_id=batch_id, created_by=created_by, images_bucket=images_bucket
    )
    return created_book


def create_batch(*, name: str = "batch") -> int:
    session = TestingSessionLocal()
    try:
        user = User(
            email=f"{name.replace(' ', '-')}-owner@example.com",
            full_name=f"{name} owner",
            hashed_password="hashed",
        )
        session.add(user)
        session.flush()

        batch = Batch(
            name=name,
            description=f"{name} description",
            created_by=user.email,
        )
        session.add(batch)
        session.commit()
        session.refresh(batch)
        return batch.id
    finally:
        session.close()


@pytest.mark.asyncio
async def test_create_book_sets_defaults(book_repository: BookRepository):
    batch_id = create_batch(name="defaults")
    created_book = await create_book(book_repository, batch_id, "images")

    assert created_book is not None
    assert created_book.batch_id == batch_id
    assert created_book.images_bucket == "images"
    assert created_book.process_state == ProcessState.CREATED
    assert created_book.record_state == RecordState.NEW
    assert created_book.id is not None


@pytest.mark.asyncio
async def test_create_book_without_commit_is_visible_in_same_session(
    book_repository: BookRepository,
):
    batch_id = create_batch(name="no-commit")
    session = TestingSessionLocal()
    try:
        batch = session.get(Batch, batch_id)
        created_by = batch.created_by if batch else None
    finally:
        session.close()

    created_book = await book_repository.create_book(
        batch_id=batch_id, created_by=created_by, auto_commit=False
    )
    fetched = await book_repository.get_book_by_id(created_book.id)

    assert created_book.id is not None
    assert fetched is not None
    assert fetched.id == created_book.id
    assert fetched.batch_id == batch_id


@pytest.mark.asyncio
async def test_get_book_by_id_and_missing(book_repository: BookRepository):
    batch_id = create_batch(name="by-id")
    created_book = await create_book(book_repository, batch_id)

    fetched = await book_repository.get_book_by_id(created_book.id)
    missing = await book_repository.get_book_by_id(999999)

    assert fetched is not None
    assert fetched.id == created_book.id
    assert missing is None


@pytest.mark.asyncio
async def test_get_book_by_batch_returns_only_matching_batch(
    book_repository: BookRepository,
):
    batch_a = create_batch(name="batch-a")
    batch_b = create_batch(name="batch-b")
    book_a1 = await create_book(book_repository, batch_a)
    book_a2 = await create_book(book_repository, batch_a)
    await create_book(book_repository, batch_b)

    books_in_a = await book_repository.get_book_by_batch(batch_a)
    ids_in_a = {book.id for book in books_in_a}

    assert ids_in_a == {book_a1.id, book_a2.id}


@pytest.mark.asyncio
async def test_get_batch_name_for_book_and_missing(book_repository: BookRepository):
    batch_id = create_batch(name="named batch")
    created_book = await create_book(book_repository, batch_id)

    name = await book_repository.get_batch_name_for_book(created_book.id)
    missing = await book_repository.get_batch_name_for_book(999999)

    assert name == "named batch"
    assert missing is None


@pytest.mark.asyncio
async def test_get_books_paginated_with_filters(book_repository: BookRepository):
    batch_a = create_batch(name="filter-a")
    batch_b = create_batch(name="filter-b")
    matching = await create_book(book_repository, batch_a)
    non_matching_state = await create_book(book_repository, batch_a)
    await create_book(book_repository, batch_b)

    await book_repository.update_book_process_state(
        non_matching_state.id, ProcessState.COMPLETED
    )

    books, total = await book_repository.get_books_paginated(
        page=1,
        page_size=10,
        process_state=ProcessState.CREATED,
        record_state=RecordState.NEW,
        batch_id=batch_a,
    )

    assert total == 1
    assert len(books) == 1
    assert books[0].id == matching.id


@pytest.mark.asyncio
async def test_get_books_paginated_filters_by_search_query_title_and_author(
    book_repository: BookRepository,
):
    batch_id = create_batch(name="search-books")
    title_match = await create_book(book_repository, batch_id)
    author_match = await create_book(book_repository, batch_id)
    non_match = await create_book(book_repository, batch_id)

    await book_repository.update_book_extracted_metadata(
        title_match.id,
        title="The Hobbit",
        author="J.R.R. Tolkien",
        year_of_publishing=1937,
    )
    await book_repository.update_book_extracted_metadata(
        author_match.id,
        title="Silmarillion Notes",
        author="Christopher Tolkien",
        year_of_publishing=1977,
    )
    await book_repository.update_book_extracted_metadata(
        non_match.id,
        title="Dune",
        author="Frank Herbert",
        year_of_publishing=1965,
    )

    books, total = await book_repository.get_books_paginated(
        page=1,
        page_size=10,
        batch_id=batch_id,
        search_query="tolkien",
    )

    returned_ids = {book.id for book in books}
    assert total == 2
    assert returned_ids == {title_match.id, author_match.id}


@pytest.mark.asyncio
async def test_get_books_paginated_ignores_empty_search_query(
    book_repository: BookRepository,
):
    batch_id = create_batch(name="empty-search-books")
    book_without_metadata = await create_book(book_repository, batch_id)

    books, total = await book_repository.get_books_paginated(
        page=1,
        page_size=10,
        batch_id=batch_id,
        search_query="",
    )

    assert total == 1
    assert len(books) == 1
    assert books[0].id == book_without_metadata.id


@pytest.mark.asyncio
async def test_get_books_paginated_sorts_by_created_and_modified_timestamps(
    book_repository: BookRepository,
):
    batch_id = create_batch(name="sort-books")

    oldest_created = Book(
        batch_id=batch_id,
        created_by="user",
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        modified_at=datetime(2024, 1, 3, tzinfo=timezone.utc),
    )
    middle_created = Book(
        batch_id=batch_id,
        created_by="user",
        created_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
        modified_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
    )
    newest_created = Book(
        batch_id=batch_id,
        created_by="user",
        created_at=datetime(2024, 1, 3, tzinfo=timezone.utc),
        modified_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
    )

    book_repository.db.add(oldest_created)
    book_repository.db.add(middle_created)
    book_repository.db.add(newest_created)
    await book_repository.db.commit()

    by_created_desc, _ = await book_repository.get_books_paginated(
        page=1,
        page_size=10,
        batch_id=batch_id,
        sort_by=TimestampSortField.CREATED_AT,
        sort_order=SortOrder.DESC,
    )
    by_created_asc, _ = await book_repository.get_books_paginated(
        page=1,
        page_size=10,
        batch_id=batch_id,
        sort_by=TimestampSortField.CREATED_AT,
        sort_order=SortOrder.ASC,
    )
    by_modified_desc, _ = await book_repository.get_books_paginated(
        page=1,
        page_size=10,
        batch_id=batch_id,
        sort_by=TimestampSortField.MODIFIED_AT,
        sort_order=SortOrder.DESC,
    )
    by_modified_asc, _ = await book_repository.get_books_paginated(
        page=1,
        page_size=10,
        batch_id=batch_id,
        sort_by=TimestampSortField.MODIFIED_AT,
        sort_order=SortOrder.ASC,
    )

    assert [book.id for book in by_created_desc] == [
        newest_created.id,
        middle_created.id,
        oldest_created.id,
    ]
    assert [book.id for book in by_created_asc] == [
        oldest_created.id,
        middle_created.id,
        newest_created.id,
    ]
    assert [book.id for book in by_modified_desc] == [
        oldest_created.id,
        middle_created.id,
        newest_created.id,
    ]
    assert [book.id for book in by_modified_asc] == [
        newest_created.id,
        middle_created.id,
        oldest_created.id,
    ]


@pytest.mark.asyncio
async def test_book_revision_updates_record_state(book_repository: BookRepository):
    batch_id = create_batch()
    book = await create_book(book_repository, batch_id)

    await book_repository.update_book_revision(book.id, {"test": "test"})

    book_updated = await book_repository.get_book_by_id(book.id)
    assert book_updated is not None
    assert book_updated.record_state == RecordState.EDITED


@pytest.mark.asyncio
async def test_update_book_process_state_updates_error(book_repository: BookRepository):
    batch_id = create_batch(name="process-state")
    created_book = await create_book(book_repository, batch_id)

    updated = await book_repository.update_book_process_state(
        created_book.id,
        ProcessState.FAILED,
        "processing failed",
    )

    assert updated is not None
    assert updated.process_state == ProcessState.FAILED
    assert updated.error_message == "processing failed"


@pytest.mark.asyncio
async def test_update_book_record_state_updates_existing_book(
    book_repository: BookRepository,
):
    batch_id = create_batch(name="record-state")
    created_book = await create_book(book_repository, batch_id)

    updated = await book_repository.update_book_record_state(
        created_book.id, RecordState.REVIEWED
    )

    assert updated is not None
    assert updated.record_state == RecordState.REVIEWED


@pytest.mark.asyncio
async def test_update_book_record_state_missing_returns_none(
    book_repository: BookRepository,
):
    updated = await book_repository.update_book_record_state(
        999999, RecordState.REVIEWED
    )
    assert updated is None


@pytest.mark.asyncio
async def test_update_book_error_message_sets_and_clears_error(
    book_repository: BookRepository,
):
    batch_id = create_batch(name="error-message")
    created_book = await create_book(book_repository, batch_id)

    updated = await book_repository.update_book_error_message(
        created_book.id, "something broke"
    )

    assert updated is not None
    assert updated.error_message == "something broke"

    cleared = await book_repository.update_book_error_message(created_book.id, None)

    assert cleared is not None
    assert cleared.error_message is None


@pytest.mark.asyncio
async def test_update_book_error_message_missing_returns_none(
    book_repository: BookRepository,
):
    updated = await book_repository.update_book_error_message(999999, "missing")

    assert updated is None


@pytest.mark.asyncio
async def test_update_book_extracted_record_updates_payload_and_state(
    book_repository: BookRepository,
):
    batch_id = create_batch(name="extracted")
    created_book = await create_book(book_repository, batch_id)
    payload = {"fields": [{"tag": "245", "value": "Title"}]}

    was_updated = await book_repository.update_book_extracted_record(
        created_book.id,
        payload,
        process_state=ProcessState.READY,
    )
    refreshed = await book_repository.get_book_by_id(created_book.id)

    assert was_updated is True
    assert refreshed is not None
    assert refreshed.extracted_MARC_record == payload
    assert refreshed.process_state == ProcessState.READY


@pytest.mark.asyncio
async def test_update_book_extracted_record_missing_returns_false(
    book_repository: BookRepository,
):
    was_updated = await book_repository.update_book_extracted_record(
        999999,
        {"fields": []},
    )

    assert was_updated is False


@pytest.mark.asyncio
async def test_update_book_revision_and_metadata(book_repository: BookRepository):
    batch_id = create_batch(name="revision-metadata")
    created_book = await create_book(book_repository, batch_id)
    revised = {"record_id": "r-1", "leader": "abc"}

    revision_ok = await book_repository.update_book_revision(created_book.id, revised)
    updated = await book_repository.update_book_extracted_metadata(
        created_book.id,
        "The Title",
        "The Author",
        1899,
    )

    assert revision_ok is True
    assert updated is not None
    assert updated.last_edited_record == revised
    assert updated.title == "The Title"
    assert updated.author == "The Author"
    assert updated.year_of_publishing == 1899


@pytest.mark.asyncio
async def test_update_book_revision_metadata_and_workflow_missing_return_failure(
    book_repository: BookRepository,
):
    revision_ok = await book_repository.update_book_revision(999999, {"leader": "abc"})
    metadata = await book_repository.update_book_extracted_metadata(
        999999, "The Title", "The Author", 1899
    )
    workflow = await book_repository.update_hatchet_workflow_id(
        999999, "wf-999", ProcessState.SCHEDULED
    )

    assert revision_ok is False
    assert metadata is None
    assert workflow is None


@pytest.mark.asyncio
async def test_update_workflow_id_provenance_and_existing_records(
    book_repository: BookRepository,
):
    batch_id = create_batch(name="workflow-provenance")
    created_book = await create_book(book_repository, batch_id)
    provenance = {
        "100_a": [Step(kind=StepKind.EXTRACTION, description="extraction").model_dump()]
    }
    existing_records = [
        ExistingMARCRecord(record_id="1", leader="leader", source="NKC"),
        ExistingMARCRecord(record_id="2", leader="leader", source="LOC"),
    ]

    workflow_updated = await book_repository.update_hatchet_workflow_id(
        created_book.id, "wf-999", ProcessState.SCHEDULED
    )
    provenance_ok = await book_repository.update_book_provenance(
        created_book.id, provenance
    )
    existing_ok = await book_repository.update_book_existing_records(
        created_book.id, existing_records
    )
    refreshed = await book_repository.get_book_by_id(created_book.id)

    assert workflow_updated is not None
    assert workflow_updated.hatchet_workflow_id == "wf-999"
    assert workflow_updated.process_state == ProcessState.SCHEDULED
    assert provenance_ok is True
    assert existing_ok is True
    assert refreshed is not None
    assert refreshed.provenance == provenance
    assert refreshed.existing_MARC_records == [r.model_dump() for r in existing_records]


@pytest.mark.asyncio
async def test_update_provenance_and_existing_records_missing_return_false(
    book_repository: BookRepository,
):
    provenance_ok = await book_repository.update_book_provenance(999999, {"245_a": []})
    existing_ok = await book_repository.update_book_existing_records(999999, [])

    assert provenance_ok is False
    assert existing_ok is False


@pytest.mark.asyncio
async def test_delete_book_existing_and_missing(book_repository: BookRepository):
    batch_id = create_batch(name="delete")
    created_book = await create_book(book_repository, batch_id)

    deleted_existing = await book_repository.delete_book(created_book.id)
    deleted_missing = await book_repository.delete_book(999999)
    fetched_after_delete = await book_repository.get_book_by_id(created_book.id)

    assert deleted_existing is True
    assert deleted_missing is False
    assert fetched_after_delete is None
    assert created_book is not None
