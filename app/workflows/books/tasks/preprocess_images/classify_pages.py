from app.utils import encode_image
from PIL import Image
from app.schemas.protocols import LLMClient
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionContentPartParam
from typing import cast
from app.schemas.workflow.image import (
    BookImagesClassificationLLMList,
    BookImagesClassificationList,
    BookImage,
)
from .image_utils import pil_image_to_opencv, detect_apriltag
import cv2

# TODO: add Index classification - nejdriv si ale musim rozmyslet, jak udelat, aby mohla mit stranka vice kategorii, protoze index je obcas zaroven posledni cislovana stranka.
# - Index - page list of words or phrases ('headings') and associated pointers ('locators') to where useful material relating to that heading can be found
prompt_classification = """
You are a bibliographic expert helping to digitize books. You will receive a few images from a single book. The images generally correspond to: Front Cover, Title Page, Impressum, Table of Contents, and the Last Numbered Page—but they may be in mixed order or some may be missing.

Your task is to analyze the images and extract specific bibliographic data into a JSON format.

possible page types:
- BookCover - the front cover of the book
- TitlePage - the page containing the main title of the book
- Impressum - mandatory statement of the ownership and authorship of a document.
- TableofContents - the page listing the chapters or sections of the book
- Map - page contains a map as an attachment of the book.
- EndPage - the last numbered page of the book


Step 1: Analyze each image and determine its type (e.g., "BookCover", "TitlePage", "Impressum", "Map", "TableofContents", "EndPage").
Step 2: Respond with a JSON object containing the classification of each image in the order they were provided.

respond in JSON format containing "image_classification" field (list of identified image types in order of input).:
    example:
    {{
        "image_classification": ["FrontPage", "Impressum", "TableofContents", "Cover", "Index", "EndPage"]
    }}


"""


def contains_fiducial_mark(image: Image.Image) -> bool:
    opencv_image = pil_image_to_opencv(image)
    gray_img = cv2.cvtColor(opencv_image, cv2.COLOR_BGR2GRAY)
    corners, ids, _ = detect_apriltag(gray_img)
    return bool(corners and ids)


def find_img_with_fiducial_mark(images: list[Image.Image]) -> int | None:
    for i, pil_image in enumerate(images):
        if contains_fiducial_mark(pil_image):
            return i
    return None


def classify_images(
    images: list[Image.Image], llm_client: LLMClient, model: str
) -> BookImagesClassificationList:
    base64_imgs = [encode_image(image) for image in images]

    content: list[ChatCompletionContentPartParam] = [
        {"type": "text", "text": prompt_classification},
    ]
    for base64_img in base64_imgs:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"},
            }
        )

    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "user",
            "content": content,
        },
    ]
    try:
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=BookImagesClassificationLLMList,
            temperature=0.1,
        )
        result_obj = cast(BookImagesClassificationList, result_obj)
    except Exception:
        raise
    return result_obj


def assign_page_types(
    page_images_names: list[int],
    classification: BookImagesClassificationList,
) -> list[BookImage]:
    from app.schemas.workflow.image import PageType

    page_types = []
    for img_id, page_type_str in zip(
        page_images_names, classification.image_classification
    ):
        # Convert string to PageType enum
        page_type_enum = PageType(page_type_str) if page_type_str else None
        page_type = BookImage(image_id=img_id, page_type=page_type_enum)
        page_types.append(page_type)

    return page_types
