from shared.utils import encode_image
from PIL import Image
from shared.models.protocols import LLMClient
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionContentPartParam
from typing import cast

from shared.models.workflow.image import (
    BookImagesClassification,
    BookImagesClassificationList,
    BookImage,
)

prompt_classification = """
You are a bibliographic expert helping to digitize books. You will receive a few images from a single book. The images generally correspond to: Front Cover, Title Page, Impressum, Table of Contents, and the Last Numbered Page—but they may be in mixed order or some may be missing.

Your task is to analyze the images and extract specific bibliographic data into a JSON format.

possible page types:
- BookCover - the front cover of the book
- TitlePage - the page containing the main title of the book
- Impressum - mandatory statement of the ownership and authorship of a document.
- TableofContents - the page listing the chapters or sections of the book
- EndPage - the last numbered page of the book


Step 1: Analyze each image and determine its type (e.g., "BookCover", "TitlePage", "Impressum", "TableofContents", "EndPage").
Step 2: Respond with a JSON object containing the classification of each image in the order they were provided.

respond in JSON format containing "image_classification" field (list of identified image types in order of input).:
    example:
    {{
        "image_classification": ["FrontPage", "Impressum", "TableofContents", "Cover", "EndPage"]
    }}


"""


def classify_images(
    images: list[Image.Image], llm_client: LLMClient, model: str
) -> BookImagesClassificationList:
    base64_imgs = [encode_image(img) for img in images]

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
            response_format=BookImagesClassificationList,
            temperature=0.1,
        )
        result_obj = cast(BookImagesClassificationList, result_obj)
    except Exception as e:
        raise e
    return result_obj


def assign_page_types(
    page_images_names: list[str],
    bucket: str,
    classification: BookImagesClassificationList,
):
    page_types = []
    for image_name, page_type in zip(
        page_images_names, classification.image_classification
    ):
        page_type = BookImage(image_id=image_name, page_type=page_type)
        page_types.append(page_type)

    return BookImagesClassification(images=page_types, bucket=bucket)
