import logging
from hatchet_sdk import Context
from datetime import timedelta

from shared.workflows.services import Services, LLMAdapter
from shared.models.workflow.state import TaskState
from shared.models.domain.book import BookRecord
from shared.models.workflow.context import WorkflowContext
from .prompt import get_extraction_prompt, get_cleaning_prompt
from .helpers.image_helpers import download_images, get_images_for_extraction
from .helpers.llm_helpers import extract_bib_info, clean_record
from .helpers.marc_helpers import assign_fields, assign_name_roles

logger = logging.getLogger(__name__)


def register(workflow, services: Services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    async def assign_bib_info(input: BookRecord, ctx: Context) -> WorkflowContext:
        """
        Task for extracting and assigning bibliographic information from OCR text and book images

        Args:
            input (BookRecord): The book record containing book ID and image references.
            ctx (Context): The Hatchet task context.
        Returns:
            WorkflowContext: The updated workflow context object with extracted bibliographic information.
        """
        logger.info(f"Starting assign_bib_info task for book: {input.book_id}")

        if parents and len(parents) > 0:
            ocr_task_output = ctx.task_output(parents[0])
            logger.debug(f"Retrieved output from parent task: {parents[0]}")
        else:
            logger.error("No parent task provided for assign_bib_info")
            await services.db_service.update_book_state(
                input.book_id,
                TaskState.FAILED,
                "Assign bibliographic info task requires a parent task",
            )
            raise ValueError("Parent task is required for assign_bib_info")

        try:
            workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
                ocr_task_output
            )
            logger.debug("Successfully validated workflow context from parent task")
        except Exception as e:
            await services.db_service.update_book_state(
                input.book_id,
                TaskState.FAILED,
                "Failed to validate workflow context from parent task",
            )
            logger.error(f"Failed to validate workflow context: {e}", exc_info=True)
            raise

        processed_image_names = services.storage.list_book_images(
            "images", input.book_id, "processed"
        )
        logger.info(
            f"Found {len(processed_image_names)} processed images for book {input.book_id}"
        )
        llm_client = LLMAdapter(services.llm_api)
        extraction_prompt = get_extraction_prompt(workflow_ctx.raw_ocr_text)
        try:
            images = download_images(services.storage, processed_image_names)
            base64_images = get_images_for_extraction(images)
            extracted_bibliography_data = extract_bib_info(
                llm_client, services.vision_model, extraction_prompt, base64_images
            )
            cleaning_prompt = get_cleaning_prompt(extracted_bibliography_data)
            extracted_bibliography_data = clean_record(
                llm_client, "gemini-2.5-flash", cleaning_prompt
            )
            workflow_ctx.raw_extracted_bibliography = extracted_bibliography_data
            workflow_ctx.responsible_persons = assign_name_roles(
                extracted_bibliography_data
            )
            with services.get_skc_connection() as SKC_connection:
                assign_fields(workflow_ctx, SKC_connection, processed_image_names)

            logger.info(
                f"Successfully completed assign_bib_info task for book: {input.book_id}"
            )
            return workflow_ctx
        except Exception as e:
            await services.db_service.update_book_state(
                input.book_id,
                TaskState.FAILED,
                f"Failed to complete assign_bib_info task: {str(e)}",
            )
            logger.error(
                f"Failed to complete assign_bib_info task for book {input.book_id}: {e}",
                exc_info=True,
            )
            raise

    return assign_bib_info
