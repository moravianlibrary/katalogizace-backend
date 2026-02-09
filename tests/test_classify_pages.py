import pytest
from unittest.mock import MagicMock
from PIL import Image
from app.workflows.tasks.preprocess_images.classify_pages import (
    classify_images,
    assign_page_types,
)
from app.models.workflow.image import BookImagesClassificationList, BookImage


@pytest.fixture
def mock_llm_client():
    return MagicMock()


def test_classify_images(mock_llm_client):
    # Create dummy images
    img1 = Image.new("RGB", (10, 10), color="red")
    img2 = Image.new("RGB", (10, 10), color="blue")
    images = [img1, img2]

    # Expected result
    expected_classification = BookImagesClassificationList(
        image_classification=["FrontCover", "TitlePage"]
    )

    # Setup mock
    mock_llm_client.chat_completion_structured_output.return_value = (
        expected_classification
    )

    # Call function
    result = classify_images(images, mock_llm_client, "gpt-4o")

    # Assertions
    assert result == expected_classification

    # Verify LLM client was called correctly
    mock_llm_client.chat_completion_structured_output.assert_called_once()
    call_args = mock_llm_client.chat_completion_structured_output.call_args
    assert call_args.kwargs["model"] == "gpt-4o"
    assert call_args.kwargs["response_format"] == BookImagesClassificationList

    # Verify messages structure
    messages = call_args.kwargs["messages"]
    assert len(messages) == 1
    assert messages[0]["role"] == "user"
    content = messages[0]["content"]
    # 1 text part + 2 image parts
    assert len(content) == 3
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image_url"
    assert content[2]["type"] == "image_url"


def test_assign_page_types():
    from app.schemas.workflow.image import PageType

    page_names = ["img1.jpg", "img2.jpg"]
    classification = BookImagesClassificationList(
        image_classification=["FrontCover", "TitlePage"]
    )

    result = assign_page_types(page_names, classification)

    assert len(result) == 2
    assert isinstance(result[0], BookImage)
    assert result[0].image_id == "img1.jpg"
    assert result[0].page_type == PageType.FRONT_COVER
    assert result[1].image_id == "img2.jpg"
    assert result[1].page_type == PageType.TITLE_PAGE


def test_classify_images_error(mock_llm_client):
    images = [Image.new("RGB", (10, 10))]
    mock_llm_client.chat_completion_structured_output.side_effect = Exception(
        "LLM Error"
    )

    with pytest.raises(Exception, match="LLM Error"):
        classify_images(images, mock_llm_client, "gpt-4o")
