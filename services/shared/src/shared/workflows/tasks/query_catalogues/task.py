from typing import Optional
from hatchet_sdk import Context
from datetime import timedelta
from shared.models.catalogues.authority import Role
from shared.models.workflow.context import WorkflowContext
from shared.models.MARC.records import ExistingMARCRecord
import logging

from shared.workflows.tasks.query_catalogues.query_SUDOC import (
    search_for_existing_records_SUDOC,
)
from .query_SKC import search_for_existing_records_SKC
from .query_LOC import search_for_existing_records_LOC
from .query_DNB import (
    search_for_existing_records_all_DNB as search_for_existing_records_DNB,
)
from shared.workflows.services import Services
from .create_candidates import process_people

LEV_MIN = 0.65
BIRTH_BUFFER = 10

logger = logging.getLogger(__name__)


def get_title_for_search(
    workflow_ctx: WorkflowContext, use_subtitle: bool = True
) -> Optional[str]:
    if workflow_ctx.normalized_title:
        title = workflow_ctx.normalized_title
        if use_subtitle and workflow_ctx.normalized_subtitle:
            title += " " + workflow_ctx.normalized_subtitle
        return title
    elif workflow_ctx.raw_extracted_bibliography.title:
        title = workflow_ctx.raw_extracted_bibliography.title
        if use_subtitle and workflow_ctx.raw_extracted_bibliography.subtitle:
            title += " " + workflow_ctx.raw_extracted_bibliography.subtitle
        return title
    else:
        return None


def search_multiple_catalogues(
    services: Services,
    title: Optional[str],
    authors: list[str],
    year: Optional[int],
    isbn: Optional[str],
) -> list[ExistingMARCRecord]:
    """
    Search for existing records across multiple library catalogs.

    Args:
        services: Services instance with Z39.50 connections
        title: Book title to search for
        authors: List of author names
        year: Year of publication
        isbn: ISBN number

    Returns:
        List of all matching records from all catalogs
    """
    all_existing_records: list[ExistingMARCRecord] = []

    def search_skc():
        with services.get_skc_connection() as conn:
            return search_for_existing_records_SKC(conn, title, authors, year, isbn)

    skc_records = services.with_z3950_retry(
        search_skc,
        max_retries=3,
        operation_name=f"SKC search for '{title}'",
    )
    if skc_records:
        logger.info(f"Found {len(skc_records)} records in SKC")
        all_existing_records.extend(skc_records)

    def search_loc():
        with services.get_loc_connection() as conn:
            return search_for_existing_records_LOC(
                conn, title, authors, year, source="Library of Congress"
            )

    loc_records = services.with_z3950_retry(
        search_loc,
        max_retries=3,
        operation_name=f"LOC search for '{title}'",
    )
    if loc_records:
        logger.info(f"Found {len(loc_records)} records in LOC")
        all_existing_records.extend(loc_records)

    # DNB uses SRU, so no Z39.50 connection needed
    dnb_records = search_for_existing_records_DNB(title, authors, year)
    if dnb_records:
        logger.info(f"Found {len(dnb_records)} records in DNB")
        all_existing_records.extend(dnb_records)

    def search_sudoc():
        with services.get_sudoc_connection() as conn:
            return search_for_existing_records_SUDOC(
                conn, title, authors, year, source="SUDOC"
            )

    sudoc_records = services.with_z3950_retry(
        search_sudoc,
        max_retries=3,
        operation_name=f"SUDOC search for '{title}'",
    )
    if sudoc_records:
        logger.info(f"Found {len(sudoc_records)} records in SUDOC")
        all_existing_records.extend(sudoc_records)
    logger.info(
        f"Found {len(all_existing_records)} total existing book records across all catalogs"
    )
    return all_existing_records


def register(workflow, services: Services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=4))
    async def query_catalogues(input, ctx: Context) -> WorkflowContext:
        logger.info(f"Starting query_catalogues task for book: {input.book_id}")

        if not parents or len(parents) == 0:
            logger.error("No parent task provided for query_catalogues")
            raise ValueError("Parent task is required for query_catalogues")

        try:
            parent_task_output = ctx.task_output(parents[0])
            logger.debug(f"Retrieved output from parent task: {parents[0]}")
            workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
                parent_task_output
            )
            logger.debug("Successfully validated workflow context from parent task")
        except Exception as e:
            raise e

        extracted_bib_data = workflow_ctx.raw_extracted_bibliography
        try:
            authors = list(
                filter(
                    lambda person: Role.AUTHOR in person.roles,
                    workflow_ctx.responsible_persons,
                )
            )
            authors_names = [author.lemmatized_name for author in authors]
            title = get_title_for_search(workflow_ctx)
            year = extracted_bib_data.year_of_publishing
            isbn = extracted_bib_data.isbn

            logger.info(
                f"Searching for existing records: title='{title}', "
                f"authors={authors_names}, year={year}, isbn={isbn}"
            )

            existing_records = search_multiple_catalogues(
                services, title, authors_names, year, isbn
            )
            if len(existing_records) == 0:
                title_without_subtitle = get_title_for_search(
                    workflow_ctx, use_subtitle=False
                )
                if title_without_subtitle and title_without_subtitle != title:
                    logger.info(
                        f"No records found, retrying search without subtitle: title='{title_without_subtitle}'"
                    )
                    existing_records = search_multiple_catalogues(
                        services, title_without_subtitle, authors_names, year, isbn
                    )

            if existing_records:
                await services.db_service.upload_existing_records(
                    input.book_id, existing_records
                )
        except Exception as e:
            logger.error(f"Failed to search for existing records: {e}", exc_info=True)

        try:
            process_people(workflow_ctx, services)
            logger.info(
                f"Successfully completed query_catalogues task for book: {input.book_id}"
            )
        except Exception as e:
            logger.error(
                f"Failed to complete query_catalogues task for book {input.book_id}: {e}",
                exc_info=True,
            )
            raise e

        return workflow_ctx

    return query_catalogues
