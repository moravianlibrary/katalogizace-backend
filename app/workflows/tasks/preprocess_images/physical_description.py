from app.utils import encode_image
from PIL import Image
from app.schemas.protocols import LLMClient
from openai.types.chat import ChatCompletionMessageParam
from app.schemas.workflow.physical_description import (
    PhysicalDescription,
    PhysicalDescriptionLLM,
)
from typing import cast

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


def extract_physical_description(
    image: Image.Image, llm_client: LLMClient, model: str
) -> PhysicalDescription:
    base64_img = encode_image(image)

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

    # Here run the script to measure the height and width of the book
    # TODO

    # Convert PhysicalDescriptionLLM to PhysicalDescription
    llm_result = cast(PhysicalDescriptionLLM, result_obj)
    return PhysicalDescription(
        last_page_number=llm_result.last_page_number,
        pagination_type=llm_result.pagination_type,
        height=None,  # TODO: Measure height from image
        width=None,  # TODO: Measure width from image
    )
