from hatchet_sdk import Context
from shared.utils import encode_image
from datetime import timedelta
import logging
from shared.models.pipelineModels import WorkflowContext

logger = logging.getLogger(__name__)


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def extract_OCR(input, ctx: Context) -> WorkflowContext:
        preprocessing_task_output = ctx.task_output(parents[0])
        workflow_ctx: WorkflowContext = (
            WorkflowContext.model_validate(preprocessing_task_output)
        )
        processed_image_names = services.storage.list_book_images(
            "images", input.storage_book_uuid, "processed"
        )
        images = [
            services.storage.download_image("images", key)
            for key in processed_image_names
        ]
        logger.info(
            f"Book {input.storage_book_uuid} has {len(images)} for OCR extraction"
        )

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
                            "text": "Return the plain text representation of these documents as if you were reading them naturally. \n Do not include any other text",
                        }
                    ],
                }
            ],
            temperature=0.2,
        )
        print(completion.choices[0].message.content)
        workflow_ctx.raw_ocr_text = completion.choices[0].message.content
        return workflow_ctx

    return extract_OCR
