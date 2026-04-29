from app.catalogue.search import run_record_search, SearchCatalogue
import asyncio
import logging
from datetime import timedelta

from hatchet_sdk import Context

from app.schemas.book import BookRecord
from app.schemas.domain.bibliography_extraction import ScriptSystem
from app.schemas.workflow.context import WorkflowContext
from app.transliterate.cyrillic import ISO639_TO_SUPPORTED_MAP, transliterate_record
from app.workflows.books.tasks.postprocessing.render import (
    render_MARC_json_candidates,
    select_best_candidates,
)
from app.workflows.helpers.extracted_to_existing import extracted_to_existing_marc
from app.workflows.workflow_services import WorkflowServices

from app.workflows.books.tasks.assign_bib_info.helpers.image_helpers import download_images, get_images_for_extraction
from app.workflows.books.tasks.assign_bib_info.helpers.llm_helpers import extract_bib_info
from app.MARC.assignment.assign import assign_fields
from app.MARC.people_f100_700.people import assign_name_roles
from app.workflows.books.tasks.assign_bib_info.prompt import get_extraction_prompt
from app.workflows.books.workflow_helpers import _parse_workflow_context
from app.domain.enums.image import ImageCategory

logger = logging.getLogger(__name__)

EXTRACTION_PAGE_TYPES = {
    ImageCategory.IMPRESSUM,
    ImageCategory.TITLE_PAGE,
    ImageCategory.UNKNOWN,
}


async def _resolve_images_for_extraction(
    input: BookRecord, workflow_ctx: WorkflowContext, services: WorkflowServices
) -> list[str]:
    images_for_extraction = [
        f"{input.book_id}/processed/{img.image_id}.jpg"
        for img in workflow_ctx.images
        if any(category in EXTRACTION_PAGE_TYPES for category in img.page_categories)
    ]
    if not images_for_extraction:
        images_for_extraction = [
            f"{input.book_id}/processed/{img.image_id}.jpg"
            for img in workflow_ctx.images
        ]
    return images_for_extraction



async def _extract_raw_bibliography(
    services: WorkflowServices, llm_client, images_for_extraction: list[str]
):
    images = await asyncio.to_thread(
        download_images, services.storage, images_for_extraction
    )
    base64_images = get_images_for_extraction(images)
    return await asyncio.to_thread(
        extract_bib_info,
        llm_client,
        services.vision_model,
        get_extraction_prompt(),
        base64_images,
    )


async def _assign_people_and_fields(
    workflow_ctx: WorkflowContext,
    bibliography_data,
    services: WorkflowServices,
    book_service,
    llm_client,
) -> None:
    workflow_ctx.responsible_persons = await asyncio.to_thread(
        assign_name_roles,
        bibliography_data,
        services.llm_api,
        services.text_model,
        udpipe_service_url=services.udpipe_service_url,
    )
    with services.get_SKC_connection() as skc_connection:
        await assign_fields(
            workflow_ctx,
            skc_connection,
            services.library_config,
            text_model=services.text_model,
            udpipe_service_url=services.udpipe_service_url,
            book_service=book_service,
            llm_client=llm_client,
        )


async def _apply_extracted_bibliography(
    input: BookRecord,
    workflow_ctx: WorkflowContext,
    extracted_bibliography_data,
    services: WorkflowServices,
    llm_client,
) -> None:
    workflow_ctx.raw_extracted_bibliography = extracted_bibliography_data
    workflow_ctx.needs_transliteration = (
        extracted_bibliography_data.script_system != ScriptSystem.LATIN
    )

    async with services.db_session_scope() as db_services:
        await db_services.book_service.update_book_metadata(
            input.book_id,
            extracted_bibliography_data.title,
            extracted_bibliography_data.authors,
            extracted_bibliography_data.first_year_of_publishing(),
        )
        await _assign_people_and_fields(
            workflow_ctx,
            extracted_bibliography_data,
            services,
            db_services.book_service,
            llm_client,
        )


async def _store_non_transliterated_record(
    workflow_ctx: WorkflowContext, services: WorkflowServices
) -> None:
    select_best_candidates(workflow_ctx.data_fields)
    marc_record_json = render_MARC_json_candidates(
        workflow_ctx.control_fields, workflow_ctx.data_fields
    )
    non_transliterated_record = extracted_to_existing_marc(marc_record_json)
    async with services.db_session_scope() as db_services:
        await db_services.book_service.update_existing_records(
            workflow_ctx.book_id, [non_transliterated_record]
        )


def _transliteration_supported(workflow_ctx: WorkflowContext) -> bool:
    language_iso639 = workflow_ctx.raw_extracted_bibliography.language
    if not language_iso639:
        return False
    return ISO639_TO_SUPPORTED_MAP.get(language_iso639) is not None


async def transliteration_processing(
    workflow_ctx: WorkflowContext, services: WorkflowServices
):
    # Save the non-transliterated MARC view so users can compare both versions.
    if not _transliteration_supported(workflow_ctx):
        return

    await _store_non_transliterated_record(workflow_ctx, services)
    
    found_non_transliterated_records = await run_record_search(workflow_ctx, services, [SearchCatalogue.RSL01])
    if found_non_transliterated_records:
        try:
            async with services.db_session_scope() as db_services:
                await db_services.book_service.update_existing_records(
                    workflow_ctx.book_id, found_non_transliterated_records, append_records=True
                )
        except Exception as e:
            logger.error(
                "Failed to persist existing records for book %s: %s",
                workflow_ctx.book_id,
                e,
                exc_info=True,
            )
            raise

    workflow_ctx.raw_extracted_bibliography = transliterate_record(
        workflow_ctx.raw_extracted_bibliography
    )
    workflow_ctx.data_fields = {}
    workflow_ctx.control_fields = {}
    async with services.db_session_scope() as db_services:
        await _assign_people_and_fields(
            workflow_ctx,
            workflow_ctx.raw_extracted_bibliography,
            services,
            db_services.book_service,
            services.llm_api,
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
        logger.info("Starting assign_bib_info task for book: %s", input.book_id)
        workflow_ctx = _parse_workflow_context(ctx, parents)
        images_for_extraction = await _resolve_images_for_extraction(
            input, workflow_ctx, services
        )
        if not images_for_extraction:
            raise FileNotFoundError("No images available for extraction! Failing the workflow")
        logger.info(
            "Found %d processed images for book %s",
            len(images_for_extraction),
            input.book_id,
        )

        llm_client = services.llm_api
        try:
            extracted_bibliography_data = await _extract_raw_bibliography(
                services, llm_client, images_for_extraction
            )
            await _apply_extracted_bibliography(
                input,
                workflow_ctx,
                extracted_bibliography_data,
                services,
                llm_client,
            )
            logger.info(
                "Successfully completed assign_bib_info task for book: %s",
                input.book_id,
            )

            if workflow_ctx.needs_transliteration:
                await transliteration_processing(workflow_ctx, services)

            return workflow_ctx
        except Exception as exc:
            logger.error(
                "Failed to complete assign_bib_info task for book %s: %s",
                input.book_id,
                exc,
                exc_info=True,
            )
            raise

    return assign_bib_info
