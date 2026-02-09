from app.workflows.tasks.preprocess_images.classify_pages import assign_page_types
from app.models.workflow.image import BookImagesClassificationList
import pytest
from unittest.mock import MagicMock, AsyncMock
from PIL import Image
from app.workflows.tasks.preprocess_images.classify_pages import (
    classify_images,
)


@pytest.fixture
def mock_llm_client():
    return MagicMock()


class TestPreprocessImagesTask:
    def test_assign_page_types(self):
        from app.schemas.workflow.image import PageType

        page_images_names = ["img1.jpg", "img2.jpg", "img3.jpg"]
        classification = BookImagesClassificationList(
            image_classification=["TitlePage", "TableOfContents", "FrontCover"]
        )
        result = assign_page_types(page_images_names, classification)

        assert len(result) == 3
        assert result[0].image_id == "img1.jpg"
        assert result[0].page_type == PageType.TITLE_PAGE
        assert result[1].image_id == "img2.jpg"
        assert result[1].page_type == PageType.TABLE_OF_CONTENTS
        assert result[2].image_id == "img3.jpg"
        assert result[2].page_type == PageType.FRONT_COVER

    def test_classify_images(self, mock_llm_client):
        img1 = Image.new("RGB", (10, 10), color="red")
        img2 = Image.new("RGB", (10, 10), color="blue")
        images = [img1, img2]

        expected_classification = BookImagesClassificationList(
            image_classification=["FrontCover", "TitlePage"]
        )

        mock_llm_client.chat_completion_structured_output.return_value = (
            expected_classification
        )

        result = classify_images(images, mock_llm_client, "gpt-4o")

        assert result == expected_classification

        mock_llm_client.chat_completion_structured_output.assert_called_once()
        call_args = mock_llm_client.chat_completion_structured_output.call_args
        assert call_args.kwargs["model"] == "gpt-4o"
        assert call_args.kwargs["response_format"] == BookImagesClassificationList

        messages = call_args.kwargs["messages"]
        assert len(messages) == 1
        assert messages[0]["role"] == "user"
        content = messages[0]["content"]
        assert len(content) == 3
        assert content[0]["type"] == "text"
        assert content[1]["type"] == "image_url"
        assert content[2]["type"] == "image_url"

    def test_classify_images_error(self, mock_llm_client):
        images = [Image.new("RGB", (10, 10))]
        mock_llm_client.chat_completion_structured_output.side_effect = Exception(
            "LLM Error"
        )

        with pytest.raises(Exception, match="LLM Error"):
            classify_images(images, mock_llm_client, "gpt-4o")

    def test_preprocess_image(self):
        from app.workflows.tasks.preprocess_images.image_utils import preprocess_image

        img = Image.new("RGB", (10, 10), color="white")
        preprocessed_img = preprocess_image(img)

        assert isinstance(preprocessed_img, Image.Image)
        assert preprocessed_img.mode == "L"  # Grayscale

    def test_create_thumbnail(self):
        from app.workflows.tasks.preprocess_images.image_utils import create_thumbnail

        img = Image.new("RGB", (400, 400), color="white")
        thumbnail = create_thumbnail(img, size=(100, 100))

        assert isinstance(thumbnail, Image.Image)
        assert thumbnail.size == (100, 100)

    def test_get_image_bytes_io(self):
        from app.workflows.tasks.preprocess_images.image_utils import (
            get_image_bytes_io,
        )
        import io

        img = Image.new("RGB", (10, 10), color="white")
        byte_io = get_image_bytes_io(img)

        assert isinstance(byte_io, io.BytesIO)
        byte_io.seek(0)
        data = byte_io.read()
        assert len(data) > 0

    def test_physical_description_extraction(self, mock_llm_client):
        from app.workflows.tasks.preprocess_images.physical_description import (
            extract_physical_description,
        )
        from app.models.workflow.physical_description import PhysicalDescription

        img = Image.new("RGB", (10, 10), color="white")

        expected_description = PhysicalDescription(
            last_page_number=100,
            pagination_type="arabic",
        )

        mock_llm_client.chat_completion_structured_output.return_value = (
            expected_description
        )

        result = extract_physical_description(img, mock_llm_client, "gpt-4o")

        assert result == expected_description

        mock_llm_client.chat_completion_structured_output.assert_called_once()
        call_args = mock_llm_client.chat_completion_structured_output.call_args
        assert call_args.kwargs["model"] == "gpt-4o"
        assert call_args.kwargs["response_format"] == PhysicalDescription

    def test_physical_description_extraction_error(self, mock_llm_client):
        from app.workflows.tasks.preprocess_images.physical_description import (
            extract_physical_description,
        )

        img = Image.new("RGB", (10, 10), color="white")

        mock_llm_client.chat_completion_structured_output.side_effect = Exception(
            "LLM Error"
        )

        with pytest.raises(Exception, match="LLM Error"):
            extract_physical_description(img, mock_llm_client, "gpt-4o")

    def test_upload_image_to_storage(self):
        from app.workflows.tasks.preprocess_images.upload import upload_image_to_storage

        mock_services = MagicMock()
        mock_storage = mock_services.storage
        mock_storage.upload_image.return_value = None

        img = Image.new("RGB", (10, 10), color="white")

        import asyncio

        asyncio.run(
            upload_image_to_storage(
                mock_services,
                "book123",
                "images-bucket",
                img,
                "image1",
                "processed",
            )
        )

        mock_storage.upload_image.assert_called_once()
        assert mock_storage.upload_image.call_args[0][0] == "images-bucket"
        assert mock_storage.upload_image.call_args[0][1] == "book123"
        assert mock_storage.upload_image.call_args[0][2] == "image1"
        assert mock_storage.upload_image.call_args[0][3] == "processed"

    def test_upload_image_to_storage_error(self):
        from app.workflows.tasks.preprocess_images.upload import upload_image_to_storage
        from app.models.workflow.state import ProcessState

        mock_services = MagicMock()
        mock_storage = mock_services.storage
        mock_storage.upload_image.side_effect = Exception("Storage Error")
        mock_db_service = mock_services.db_service
        mock_db_service.update_book_state = AsyncMock()

        img = Image.new("RGB", (10, 10), color="white")

        import asyncio

        with pytest.raises(Exception, match="Storage Error"):
            asyncio.run(
                upload_image_to_storage(
                    mock_services,
                    "book123",
                    "images-bucket",
                    img,
                    "image1",
                    "processed",
                )
            )

        mock_storage.upload_image.assert_called_once()
        mock_db_service.update_book_state.assert_called_once_with(
            "book123", ProcessState.FAILED, error_message="Storage Error"
        )
