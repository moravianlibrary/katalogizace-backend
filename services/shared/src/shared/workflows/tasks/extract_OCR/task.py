from hatchet_sdk import Context
from shared.utils import encode_image
from datetime import timedelta
from shared.models.schemas import BookRecord
import logging
from shared.models.pipelineModels import WorkflowContext

logger = logging.getLogger(__name__)


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def extract_OCR(input: BookRecord, ctx: Context) -> WorkflowContext:
        if parents:
            preprocessing_task_output = ctx.task_output(parents[0])
        else:
            raise ValueError("extract_OCR task requires a parent task")
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
            preprocessing_task_output
        )
        processed_image_names = services.storage.list_book_images(
            "images", input.id, "processed"
        )
        images = [
            services.storage.download_image("images", key)
            for key in processed_image_names
        ]
        logger.info(f"Book {input.id} has {len(images)} for OCR extraction")

        base64_images = [encode_image(image) for image in images]

        # Process each image separately to ensure we get OCR text from all pages
        ocr_results = []
        for i, base64_img in enumerate(base64_images):
            logger.info(f"Processing OCR for image {i + 1}/{len(base64_images)}")
            completion = services.llm_api.chat.completions.create(
                model=services.vision_model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_img}"
                                },
                            },
                            {
                                "type": "text",
                                "text": "Return the plain text representation of this document as if you were reading it naturally. \n Do not include any other text",
                            },
                        ],
                    }
                ],
                temperature=0.2,
            )
            ocr_text = completion.choices[0].message.content
            ocr_results.append(ocr_text)
            logger.info(
                f"OCR completed for image {i + 1}, extracted {len(ocr_text)} characters"
            )

        combined_ocr_text = "\n\n--- PAGE BREAK ---\n\n".join(ocr_results)
        print(f"Combined OCR text from {len(images)} pages:")
        print(combined_ocr_text)
        workflow_ctx.raw_ocr_text = combined_ocr_text
        return workflow_ctx

    return extract_OCR
