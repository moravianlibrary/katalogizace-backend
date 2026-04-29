from app.schemas.workflow.image import BookImage
from app.utils import encode_image
from PIL import Image
from openai.types.chat import ChatCompletionMessageParam
from app.schemas.workflow.physical_description import (
    PhysicalDescription,
    PhysicalDescriptionLLM,
)
from typing import cast

from app.workflows.books.tasks.preprocess_images.measure_book_size import measure_size
from app.domain.enums.image import ImageCategory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.workflows.workflow_services import LLMAdapter

prompt_extent = """
You are a bibliographic expert helping to digitize books. You will receive images of the last numbered pages (roman and arabic numbering) of a book. Your task is to analyze the image and extract specific bibliographic data into a JSON format. 

Step 1: Extract the page number from that page.
    - Look for a number in the headers (corners) or footers (center/corners).
    - Ignore numbers inside the body text.
    - If the last page is an Index or Bibliography, that counts as the last page.

respond in JSON format containing the physical_description.
    examples:
    {{
        "physical_description": {{
            "last_page_number_arabic": 342,
            "last_page_number_roman": "VII"
        }},
    }}
    or
    {{
        "physical_description": {{
            "last_page_number_arabic": 152,
            "last_page_number_roman": null
        }},
    }}


"""


def get_last_numbered_page_names(page_types: list[BookImage]) -> list[int]:
    image_ids = []
    for page in page_types:
        if ImageCategory.LAST_PAGE_ARABIC in page.page_categories:
            image_ids.append(page.image_id)
        elif ImageCategory.LAST_PAGE_ROMAN in page.page_categories:
            image_ids.append(page.image_id)
    return image_ids


def extract_physical_description(
    non_fiducial_images: list[Image.Image],
    page_types: list[BookImage],
    classification_image_ids: list[int],
    fiducial_image: Image.Image | None,
    llm_client: "LLMAdapter",
    model: str,
) -> tuple[PhysicalDescription, Image.Image | None]:
    last_numbered_pages = get_last_numbered_page_names(page_types)
    llm_result = PhysicalDescriptionLLM(
        last_page_number_arabic=None,
        last_page_number_roman=None,
    )
    if last_numbered_pages:
        last_numbered_page_indices = [
            classification_image_ids.index(last_numbered_page)
            for last_numbered_page in last_numbered_pages
        ]
        last_page_images = [non_fiducial_images[idx] for idx in last_numbered_page_indices]

        base64_imgs = [encode_image(last_page_image) for last_page_image in last_page_images]

        content = [
            {"type": "text", "text": prompt_extent}
        ]
        imgs_msgs = [
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"},
            }
            for base64_img in base64_imgs
        ]

        content.extend(imgs_msgs)

        messages: list[ChatCompletionMessageParam] = [
            {
                "role": "user",
                "content": content,
            },
        ]
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=PhysicalDescriptionLLM,
            temperature=0.1,
        )
        llm_result = cast(PhysicalDescriptionLLM, result_obj)
    width_cm: float | None = None
    height_cm: float | None = None
    annotated_img = None
    if fiducial_image is not None:
        measured_size = measure_size(fiducial_image)
        if measured_size is not None:
            measured_width_cm, measured_height_cm, annotated_img = measured_size
            width_cm = measured_width_cm
            height_cm = measured_height_cm
    # Convert PhysicalDescriptionLLM to PhysicalDescription
    return PhysicalDescription(
        last_page_number_arabic=llm_result.last_page_number_arabic,
        last_page_number_roman=llm_result.last_page_number_roman,
        height=height_cm,
        width=width_cm,
    ), annotated_img
