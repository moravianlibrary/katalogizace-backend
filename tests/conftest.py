"""
Root conftest.py for pytest configuration and shared fixtures.

This file is automatically discovered by pytest and provides fixtures
that are available across all test files.
"""

import pytest
import os
from unittest.mock import Mock, MagicMock
from shared.models.pipelineModels import WorkflowContext
from shared.models.domain.bibliography_extraction import BibliographyRecord


# Set test environment variables
@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """Set up test environment variables."""
    os.environ["ENVIRONMENT"] = "test"
    os.environ["MONGODB_URI"] = "mongodb://localhost:27017/test_katalogizace"
    os.environ["MONGODB_DB"] = "test_katalogizace_db"
    os.environ["MINIO_ENDPOINT"] = "localhost:9000"
    os.environ["MINIO_ACCESS_KEY"] = "test_access_key"
    os.environ["MINIO_SECRET_KEY"] = "test_secret_key"
    os.environ["HATCHET_CLIENT_HOST"] = "localhost:7070"
    os.environ["HATCHET_CLIENT_TOKEN"] = "test_token"

    yield

    # Cleanup after all tests
    pass


@pytest.fixture
def mock_storage():
    """Mock MinIO storage client."""
    storage = Mock()
    storage.upload_image = Mock(return_value="test_image_id")
    storage.upload_text_file = Mock(return_value="test_file_id")
    storage.download_image = Mock(return_value=b"fake_image_data")
    storage.list_book_images = Mock(return_value=["image1.jpg", "image2.jpg"])
    return storage


@pytest.fixture
def mock_llm_api():
    """Mock OpenAI/LLM API client."""
    api = Mock()

    # Mock completion response
    completion = MagicMock()
    completion.choices[0].message.content = '{"test": "data"}'
    completion.usage.total_tokens = 100

    api.chat.completions.create = Mock(return_value=completion)

    return api


@pytest.fixture
def mock_db():
    """Mock MongoDB database client."""
    db = Mock()

    # Mock collections
    db.book_records = Mock()
    db.book_records.find_one = Mock(return_value=None)
    db.book_records.insert_one = Mock()
    db.book_records.update_one = Mock()

    return db


@pytest.fixture
def sample_book_id():
    """Sample book UUID for testing."""
    return "test-book-123e4567-e89b-12d3-a456-426614174000"


@pytest.fixture
def sample_workflow_context():
    """Sample workflow context for testing."""

    return WorkflowContext(
        book_id="test-book-123",
        raw_ocr_text="Sample OCR text",
        raw_extracted_bibliography=BibliographyRecord(),
        image_refs=["image1.jpg", "image2.jpg"],
        responsible_persons=[],
        fields={},
    )
