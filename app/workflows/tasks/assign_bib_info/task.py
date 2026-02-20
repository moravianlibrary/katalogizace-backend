import logging
from hatchet_sdk import Context
from datetime import timedelta
from app.workflows.workflow_services import WorkflowServices
from app.schemas.book import BookRecord
from app.schemas.workflow.context import WorkflowContext
from .prompt import get_extraction_prompt
from .helpers.image_helpers import download_images, get_images_for_extraction
from .helpers.llm_helpers import extract_bib_info
from .helpers.MARC_helpers import assign_fields
from .helpers.people_fields import assign_name_roles
import asyncio

logger = logging.getLogger(__name__)


def register(workflow, services: WorkflowServices, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=4))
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
            raise ValueError("Parent task is required for assign_bib_info")

        try:
            workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
                ocr_task_output
            )
            logger.debug("Successfully validated workflow context from parent task")
        except Exception as e:
            logger.error(f"Failed to validate workflow context: {e}", exc_info=True)
            raise

        images_for_extraction = [
            f"{input.book_id}/processed/{img.image_id}.jpg"
            for img in workflow_ctx.images
            if img.page_type == "Impressum"
            or img.page_type == "TitlePage"
            or img.page_type == "Unknown"
        ]
        if not images_for_extraction:
            images_for_extraction = await asyncio.to_thread(
                services.storage.list_book_images,
                input.images_bucket,
                input.book_id,
                "processed",
            )
        logger.info(
            f"Found {len(images_for_extraction)} processed images for book {input.book_id}"
        )
        llm_client = services.llm_api
        extraction_prompt = get_extraction_prompt(workflow_ctx.raw_ocr_text)
        try:
            images = await asyncio.to_thread(
                download_images, services.storage, images_for_extraction
            )
            base64_images = get_images_for_extraction(images)
            extracted_bibliography_data = await asyncio.to_thread(
                extract_bib_info,
                llm_client,
                services.vision_model,
                extraction_prompt,
                base64_images,
            )
            # cleaning_prompt = get_cleaning_prompt(extracted_bibliography_data)
            # print(
            #     "Extracted bibliography data before cleaning:",
            #     extracted_bibliography_data,
            # )
            # extracted_bibliography_data = clean_record(
            #     llm_client, services.text_model, cleaning_prompt
            # )
            # print(
            #     "Extracted bibliography data after cleaning:",
            #     extracted_bibliography_data,
            # )
            workflow_ctx.raw_extracted_bibliography = extracted_bibliography_data
            async with services.db_session_scope() as db_services:
                await db_services.book_service.update_book_metadata(
                    input.book_id, extracted_bibliography_data
                )
                workflow_ctx.responsible_persons = await asyncio.to_thread(
                    assign_name_roles,
                    extracted_bibliography_data,
                    udpipe_service_url=services.udpipe_service_url,
                )
                with services.get_skc_connection() as SKC_connection:
                    await assign_fields(
                        workflow_ctx,
                        db_services.city_marc_repository,
                        SKC_connection,
                        services.library_config,
                        text_model=services.text_model,
                        udpipe_service_url=services.udpipe_service_url,
                        book_service=db_services.book_service,
                        llm_client=llm_client,
                    )

            logger.info(
                f"Successfully completed assign_bib_info task for book: {input.book_id}"
            )
            return workflow_ctx
        except Exception as e:
            logger.error(
                f"Failed to complete assign_bib_info task for book {input.book_id}: {e}",
                exc_info=True,
            )
            raise

    return assign_bib_info
