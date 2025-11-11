import pytest
from unittest.mock import Mock, MagicMock


@pytest.fixture
def mock_services():
    """Mock Services object for workflow testing."""
    services = Mock()

    # Mock storage
    services.storage = Mock()
    services.storage.download_image = Mock(return_value=b"fake_image")
    services.storage.list_book_images = Mock(return_value=["img1.jpg", "img2.jpg"])
    services.storage.upload_image = Mock(return_value="uploaded_image_id")
    services.storage.upload_text_file = Mock()

    # Mock LLM API
    services.llm_api = Mock()
    completion = MagicMock()
    completion.choices[
        0
    ].message.content = '{"title": "Test Book", "authors": ["Test Author"], "publishers": ["Test Publisher"]}'
    completion.usage.total_tokens = 150
    services.llm_api.chat.completions.create = Mock(return_value=completion)

    # Mock database
    services.db = Mock()
    services.db.book_records = Mock()

    # Model names
    services.vision_model = "test-vision-model"
    services.text_model = "test-text-model"

    return services


@pytest.fixture
def sample_ocr_text():
    """Sample OCR text for testing."""
    return """
    Test Book Title
    Author: John Doe
    Publisher: Test Publisher
    Year: 2024
    """


@pytest.fixture
def sample_bibliography_record():
    """Sample bibliography record for testing."""
    from shared.models.domain.bibliography_extraction import BibliographyRecord

    return BibliographyRecord(
        title="Test Book",
        subtitle=None,
        authors=["John Doe"],
        editors=None,
        translators=None,
        illustrators=None,
        publishers=["Test Publisher"],
        places_of_publishing=["Prague"],
        year_of_publishing=2024,
        isbn="978-0-123456-78-9",
        edition=None,
        series=None,
        volume=None,
        language="cze",
        translated_from=None,
    )
