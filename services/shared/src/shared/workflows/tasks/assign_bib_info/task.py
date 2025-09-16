from hatchet_sdk import Context
from shared.utils import encode_image, try_and_parse_response
from datetime import timedelta
from rich import print
from shared.models.extraction import BibliographyRecord
from .prompt import prompt
from .helpers import build_initial_author_object


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def assign_bib_info(input, ctx: Context) -> dict:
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
                    "content": [{"type": "text", "text": prompt}]
                    + [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_img}"
                            },
                        }
                        for base64_img in base64_images
                    ],
                },
            ],
            temperature=0.1,
        )
        try:
            response = try_and_parse_response(completion.choices[0].message.content)
        except ValueError as e:
            print(e)
            return {"result": f"failed, {e}"}
        bib = BibliographyRecord(**response)
        image_refs = processed_image_names
        author_data = build_initial_author_object(
            bib=bib,
            image_refs=image_refs,
        )
        print(author_data)
        return {"result": response}

    return assign_bib_info
