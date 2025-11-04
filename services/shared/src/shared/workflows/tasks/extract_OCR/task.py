from hatchet_sdk import Context
from shared.utils import encode_image
from datetime import timedelta
from shared.models.workflow.state import TaskState
from shared.models.domain.book import BookRecord
from shared.models.workflow.context import WorkflowContext
import logging
from shared.workflows.services import Services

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


def register(workflow, services: Services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    async def extract_OCR(input: BookRecord, ctx: Context) -> WorkflowContext:
        if parents:
            preprocessing_task_output = ctx.task_output(parents[0])
        else:
            await services.db_service.update_book_state(
                input.book_id,
                TaskState.FAILED,
                "Failed: OCR extraction had no parent task",
            )
            raise ValueError("extract_OCR task requires a parent task")
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
            preprocessing_task_output
        )
        processed_image_names = services.storage.list_book_images(
            "images", input.book_id, "processed"
        )
        images = [
            services.storage.download_image("images", key)
            for key in processed_image_names
        ]
        logger.info(f"Book {input.book_id} has {len(images)} for OCR extraction")

        base64_images = [encode_image(image) for image in images if image is not None]

        # Process each image separately to ensure we get OCR text from all pages
        ocr_results = []
        for i, base64_img in enumerate(base64_images):
            logger.info(f"Processing OCR for image {i + 1}/{len(base64_images)}")
            ocr_text = extract_image_text(base64_img, services)
            if not ocr_text:
                logger.warning(f"OCR returned empty text for image {i + 1}, skipping")
                continue
            ocr_results.append(ocr_text)
            logger.info(
                f"OCR completed for image {i + 1}, extracted {len(ocr_text)} characters"
            )

        combined_ocr_text = "\n\n--- PAGE BREAK ---\n\n".join(ocr_results)
        workflow_ctx.raw_ocr_text = combined_ocr_text
        return workflow_ctx

    return extract_OCR
