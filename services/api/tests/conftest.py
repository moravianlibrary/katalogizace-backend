"""
Pytest configuration for API tests.

This file provides fixtures specific to API testing.
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, Mock, patch
import sys
from pathlib import Path

# Add API directory to path
api_dir = Path(__file__).parent.parent
sys.path.insert(0, str(api_dir))


@pytest.fixture
def mock_mongo_client():
    """Mock AsyncMongoClient for testing."""
    with patch("app.deps.AsyncMongoClient") as mock_client_class:
        mock_cursor = Mock()
        mock_cursor.sort = Mock(return_value=mock_cursor)
        mock_cursor.skip = Mock(return_value=mock_cursor)
        mock_cursor.limit = Mock(return_value=mock_cursor)

        async def async_iter():
            for item in []:
                yield item

        mock_cursor.__aiter__ = lambda self: async_iter()

        mock_collection = Mock()
        mock_collection.find = Mock(return_value=mock_cursor)
        mock_collection.count_documents = AsyncMock(return_value=0)
        mock_collection.find_one = AsyncMock(return_value=None)
        mock_collection.insert_one = AsyncMock()
        mock_collection.update_one = AsyncMock()
        mock_collection.delete_one = AsyncMock()

        # Create mock database
        mock_db = Mock()
        mock_db.__getitem__ = Mock(
            return_value=mock_collection
        )  # db["collection_name"]
        mock_db.book_records = ()

        mock_client_instance = Mock()
        mock_client_instance.get_database.return_value = mock_db
        mock_client_instance.admin.command = AsyncMock(return_value={"ok": 1})
        mock_client_instance.close = AsyncMock()  # Make close() async

        mock_client_class.return_value = mock_client_instance

        yield mock_client_class


@pytest.fixture
def mock_minio_client():
    """Mock MinIO client for API tests."""
    with patch("app.deps.get_minio_client") as mock_get_minio:
        mock_client = Mock()
        mock_client.client.list_buckets.return_value = []
        mock_get_minio.return_value = mock_client
        yield mock_client


@pytest.fixture
def test_client(mock_mongo_client, mock_minio_client):
    """
    Create a test client for the FastAPI application.

    This fixture provides a TestClient instance with mocked dependencies.
    """
    from app.main import app

    # Override dependencies
    with TestClient(app) as client:
        yield client


@pytest.fixture
def sample_book_record():
    """Sample book record for testing."""
    from shared.models.domain.book import BookRecord
    from shared.models.workflow.state import ProcessState, RecordState
    from datetime import datetime

    return BookRecord(
        book_id="test-book-123",
        batch_id="test-batch-456",
        process_state=ProcessState.SCHEDULED,
        record_state=RecordState.NEW,
        images=[],
        images_bucket="test-bucket",
        created_at=datetime.now(),
        modified_at=datetime.now(),
    )


@pytest.fixture
def sample_upload_file():
    """Create a sample upload file for testing."""
    from io import BytesIO
    from fastapi import UploadFile

    file_content = b"fake image content"
    file = UploadFile(
        filename="test_image.jpg",
        file=BytesIO(file_content),
    )
    return file
