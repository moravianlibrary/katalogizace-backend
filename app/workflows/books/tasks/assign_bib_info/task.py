from app.schemas.domain.bibliography_extraction import ScriptSystem
from app.transliterate.cyrillic import ISO639_TO_SUPPORTED_MAP, transliterate_record
from app.workflows.helpers.extracted_to_existing import extracted_to_existing_marc
import logging
from app.workflows.books.tasks.postprocessing.render import render_MARC_json_candidates, select_best_candidates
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


async def transliteration_processing(workflow_ctx: WorkflowContext, services: WorkflowServices):
    # 1. render the current NONtransliterated record and save it as ExistingMARCRecord (to show in the right column)
    select_best_candidates(workflow_ctx.data_fields)
    marc_record_json = render_MARC_json_candidates(workflow_ctx.control_fields, workflow_ctx.data_fields)
    non_transliterated_record = extracted_to_existing_marc(marc_record_json)
    async with services.db_session_scope() as db_services:
        await db_services.book_service.update_existing_records(workflow_ctx.book_id, [non_transliterated_record])
    
    # 2. transliterate extracted_bibliography_data
    language_iso639 = workflow_ctx.raw_extracted_bibliography.language
    if language_iso639 is None:
        return None
    transliteration_supported_lang = ISO639_TO_SUPPORTED_MAP.get(language_iso639)
    if transliteration_supported_lang is None:
        return None

    workflow_ctx.raw_extracted_bibliography = transliterate_record(workflow_ctx.raw_extracted_bibliography)
    print(workflow_ctx.raw_extracted_bibliography)
    workflow_ctx.data_fields = dict()
    workflow_ctx.control_fields = dict()
    workflow_ctx.responsible_persons = await asyncio.to_thread(
        assign_name_roles,
        workflow_ctx.raw_extracted_bibliography,
        services.llm_api,
        services.text_model,
        udpipe_service_url=services.udpipe_service_url,
    )
    with services.get_SKC_connection() as SKC_connection:
        await assign_fields(
            workflow_ctx,
            SKC_connection,
            services.library_config,
            text_model=services.text_model,
            udpipe_service_url=services.udpipe_service_url,
            book_service=db_services.book_service,
            llm_client=services.llm_api
        )




def register(workflow, services: WorkflowServices, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=4))
    async def assign_bib_info(input: BookRecord, ctx: Context) -> WorkflowContext:
        """
        Task for extracting and assigning bibliographic information from book images

        Args:
            input (BookRecord): The book record containing book ID and image references.
            ctx (Context): The Hatchet task context.
        Returns:
            WorkflowContext: The updated workflow context object with extracted bibliographic information.
        """
        logger.info(f"Starting assign_bib_info task for book: {input.book_id}")

        if parents and len(parents) > 0:
            parent_task_output = ctx.task_output(parents[0])
            logger.debug(f"Retrieved output from parent task: {parents[0]}")
        else:
            raise ValueError("Parent task is required for assign_bib_info")

        try:
            workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
                parent_task_output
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
        extraction_prompt = get_extraction_prompt()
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
            workflow_ctx.raw_extracted_bibliography = extracted_bibliography_data
            workflow_ctx.needs_transliteration = extracted_bibliography_data.script_system != ScriptSystem.LATIN
            async with services.db_session_scope() as db_services:
                await db_services.book_service.update_book_metadata(
                    input.book_id, extracted_bibliography_data.title, extracted_bibliography_data.authors, extracted_bibliography_data.year_of_publishing
                )
                workflow_ctx.responsible_persons = await asyncio.to_thread(
                    assign_name_roles,
                    extracted_bibliography_data,
                    services.llm_api,
                    services.text_model,
                    udpipe_service_url=services.udpipe_service_url,
                )
                with services.get_SKC_connection() as SKC_connection:
                    await assign_fields(
                        workflow_ctx,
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

            if workflow_ctx.needs_transliteration:
                await transliteration_processing(workflow_ctx, services)

            return workflow_ctx
        except Exception as e:
            logger.error(
                f"Failed to complete assign_bib_info task for book {input.book_id}: {e}",
                exc_info=True,
            )
            raise

    return assign_bib_info
