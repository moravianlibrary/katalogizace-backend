import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime
import pytz
from app.db.DBBatchService import DBBatchService
import uuid


@pytest.fixture
def mock_db():
    db = MagicMock()
    db.batches = AsyncMock()
    db.book_records = AsyncMock()
    return db


@pytest.fixture
def db_service(mock_db):
    return DBBatchService(mock_db)


@pytest.mark.asyncio
async def test_batch_creation_sets_modified_at(db_service, mock_db):
    # Mock insert_one
    mock_db.batches.insert_one = AsyncMock()

    batch = await db_service.create_batch(
        name="Test Batch", description="Test Description", created_by="test@example.com"
    )

    assert batch.created_at is not None
    assert batch.modified_at is not None
    mock_db.batches.insert_one.assert_called_once()
    # Check that modified_at was in the document sent to MongoDB
    call_args = mock_db.batches.insert_one.call_args[0][0]
    assert "modified_at" in call_args


@pytest.mark.asyncio
async def test_add_book_to_batch_updates_modified_at(db_service, mock_db):
    batch_id = str(uuid.uuid4())
    book_id = str(uuid.uuid4())

    # Mock find_one for book existence check
    mock_db.book_records.find_one.return_value = {"book_id": book_id}
    # Mock update_one
    mock_db.batches.update_one = AsyncMock()
    mock_db.batches.update_one.return_value.modified_count = 1

    await db_service.add_book_to_batch(batch_id, book_id)

    mock_db.batches.update_one.assert_called_once()
    update_doc = mock_db.batches.update_one.call_args[0][1]
    assert "$set" in update_doc
    assert "modified_at" in update_doc["$set"]


@pytest.mark.asyncio
async def test_remove_book_from_batch_updates_modified_at(db_service, mock_db):
    batch_id = str(uuid.uuid4())
    book_id = str(uuid.uuid4())

    # Mock update_one
    mock_db.batches.update_one = AsyncMock()
    mock_db.batches.update_one.return_value.modified_count = 1

    await db_service.remove_book_from_batch(batch_id, book_id)

    mock_db.batches.update_one.assert_called_once()
    update_doc = mock_db.batches.update_one.call_args[0][1]
    assert "$set" in update_doc
    assert "modified_at" in update_doc["$set"]


@pytest.mark.asyncio
async def test_update_batch_metadata_updates_modified_at(db_service, mock_db):
    batch_id = str(uuid.uuid4())

    # Mock find_one_and_update
    mock_db.batches.find_one_and_update = AsyncMock()
    mock_db.batches.find_one_and_update.return_value = {
        "batch_id": batch_id,
        "name": "New Name",
        "created_by": "test@example.com",
        "created_at": datetime.now(pytz.timezone("CET")),
        "modified_at": datetime.now(pytz.timezone("CET")),
    }

    await db_service.update_batch(batch_id, name="New Name")

    mock_db.batches.find_one_and_update.assert_called_once()
    update_doc = mock_db.batches.find_one_and_update.call_args[0][1]
    assert "$set" in update_doc
    assert update_doc["$set"]["name"] == "New Name"
    assert "modified_at" in update_doc["$set"]
