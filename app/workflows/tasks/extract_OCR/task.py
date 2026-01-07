from hatchet_sdk import Context
from app.utils import encode_image
from datetime import timedelta
from app.workflows.workflow_services import WorkflowServices
from app.schemas.schemas.book import BookRecord
from app.schemas.workflow.context import WorkflowContext
import logging
from .call_ocr_model import extract_image_text

logger = logging.getLogger(__name__)


def register(workflow, services: WorkflowServices, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=4))
    async def extract_OCR(input: BookRecord, ctx: Context) -> WorkflowContext:
        if not parents:
            raise ValueError("extract_OCR task requires a parent task")
        preprocessing_task_output = ctx.task_output(parents[0])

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
