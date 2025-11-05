import logging

logger = logging.getLogger(__name__)


def extract_image_text(base64_img: str, services) -> str:
    completion = services.llm_api.chat.completions.create(
        model=services.vision_model,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"},
                    },
                    {
                        "type": "text",
                        "text": "Return the plain text representation of this document as if you were reading it naturally. \n Do not include any other text",
                    },
                ],
            }
        ],
        temperature=0.1,
    )
    ocr_text = completion.choices[0].message.content
    return ocr_text
