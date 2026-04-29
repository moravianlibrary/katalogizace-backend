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
You are a bibliographic expert helping to digitize books. You will receive an image of the last numbered page of a book. Your task is to analyze the image and extract specific bibliographic data into a JSON format. 


Step 1: Extract the page number from that page.
    - Look for a number in the headers (corners) or footers (center/corners).
    - Ignore numbers inside the body text.
    - If the last page is an Index or Bibliography, that counts as the last page.
    - Convert Roman numerals (e.g., "cxx") to integers if found, but prefer Arabic numerals if present on the main pagination sequence.

respond in JSON format containing the physical_description (containing "last_page_number", and "pagination_type").
    example:
    {{
        "physical_description": {{
            "last_page_number": 342,
            "pagination_type": "arabic" 
        }},
    }}


"""


def get_last_numbered_page_name(page_types: list[BookImage]) -> int | None:
    for page in page_types:
        if ImageCategory.END_PAGE in page.page_categories:
            return page.image_id
    return None


def extract_physical_description(
    non_fiducial_images: list[Image.Image],
    page_types: list[BookImage],
    classification_image_ids: list[int],
    fiducial_image: Image.Image | None,
    llm_client: "LLMAdapter",
    model: str,
) -> tuple[PhysicalDescription, Image.Image | None]:
    last_numbered_page = get_last_numbered_page_name(page_types)
    last_page_number = None
    pagination_type = None
    if last_numbered_page is not None:
        last_numbered_page_index = classification_image_ids.index(last_numbered_page)
        last_page_image = non_fiducial_images[last_numbered_page_index]

        base64_img = encode_image(last_page_image)

        content = [
            {"type": "text", "text": prompt_extent},
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"},
            },
        ]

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
        last_page_number = llm_result.last_page_number
        pagination_type = llm_result.pagination_type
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
        last_page_number=last_page_number,
        pagination_type=pagination_type,
        height=height_cm,
        width=width_cm,
    ), annotated_img
