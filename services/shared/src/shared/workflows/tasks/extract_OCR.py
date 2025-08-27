from hatchet_sdk import Context
from shared.utils import encode_image


def register(workflow, services, parents=None):
    @workflow.task(parents=parents)
    def extract_OCR(input, context: Context):
        processed_image_names = services.storage.list_book_images(
            "images", input.storage_book_uuid, "processed"
        )
        images = [
            services.storage.download_image("images", key)
            for key in processed_image_names
        ]

        base64_images = [encode_image(image) for image in images]
        completion = services.llm.chat.completions.create(
            model="qwen/qwen2.5-vl-7b",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_img}"
                            },
                        }
                        for base64_img in base64_images
                    ]
                    + [
                        {
                            "type": "text",
                            "text": "Return the plain text representation of this document as if you were reading it naturally. \n",
                        }
                    ],
                }
            ],
            temperature=0.2,
        )
        print(completion.choices[0].message.content)
        return {"result": completion.choices[0].message.content}

    return extract_OCR
