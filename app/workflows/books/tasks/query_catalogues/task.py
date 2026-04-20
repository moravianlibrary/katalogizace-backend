from app.schemas.workflow.title_normalization import TitleNormalization
from dataclasses import dataclass
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from typing import cast
from hatchet_sdk import Context
from datetime import timedelta
from app.schemas.catalogues.authority import Role, ResponsiblePerson
from app.schemas.workflow.context import WorkflowContext
from app.workflows.workflow_services import WorkflowServices
from app.schemas.MARC.records import ExistingMARCRecord
import logging

import asyncio
from app.workflows.books.tasks.query_catalogues.query_SUDOC import (
    search_for_existing_records_SUDOC,
)
from app.workflows.books.tasks.query_catalogues.query_records_caslin import search_for_existing_records
from app.workflows.books.tasks.query_catalogues.query_LOC import search_for_existing_records_LOC
from app.workflows.books.tasks.query_catalogues.query_DNB import search_for_existing_records_all_DNB
from app.workflows.books.tasks.query_catalogues.create_candidates import process_people
from app.workflows.books.workflow_helpers import _parse_workflow_context


LEV_MIN = 0.65
BIRTH_BUFFER = 10

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class SearchData:
    author_names: list[str]
    title: str | None
    year: int | None
    isbn: str | None

async def search_with_timeout(search_func, timeout: int = 60):
    loop = asyncio.get_event_loop()
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(None, search_func), timeout=timeout
        )
    except asyncio.TimeoutError:
        logger.warning(f"Search timed out after {timeout} seconds")
        return []


def get_title_for_search(
    normalized_title: str | None, normalized_subtitle: str | None, extracted_bib_data: BibliographyRecord, use_subtitle: bool = True
) -> str | None:
    if normalized_title is not None:
        title = normalized_title
        if use_subtitle and normalized_subtitle:
            title += " " + normalized_subtitle
        return title
    elif extracted_bib_data.title is not None:
        title = extracted_bib_data.title
        if use_subtitle and extracted_bib_data.subtitle is not None:
            title += " " + extracted_bib_data.subtitle
        return title
    return None


async def search_multiple_catalogues(
    services: WorkflowServices,
    search_data: SearchData 
) -> list[ExistingMARCRecord]:
    """
    Search for existing records across multiple library catalogs concurrently.

    Args:
        services: WorkflowServices instance with Z39.50 connections
        title: Book title to search for
        authors: List of author names
        year: Year of publication
        isbn: ISBN number

    Returns:
        List of all matching records from all catalogs
    """
    all_existing_records: list[ExistingMARCRecord] = []
    title, authors, year, isbn = search_data.title, search_data.author_names, search_data.year, search_data.isbn

    async def search_skc_async():
        def search_skc():
            with services.get_SKC_connection() as conn:
                return search_for_existing_records(
                    conn, title, authors, year, isbn, source="SKC"
                )

        return await search_with_timeout(
            lambda: services.with_z3950_retry(
                search_skc,
                max_retries=3,
                operation_name=f"SKC search for '{title}'",
            ),
            timeout=30,
        )

    async def search_MZK01_async():
        def search_MZK01():
            with services.get_MZK01_connection() as conn:
                return search_for_existing_records(
                    conn, title, authors, year, isbn, source="MZK01"
                )

        return await search_with_timeout(
            lambda: services.with_z3950_retry(
                search_MZK01,
                max_retries=3,
                operation_name=f"MZK01 search for '{title}'",
            ),
            timeout=30,
        )

    async def search_MZK03_async():
        def search_MZK03():
            with services.get_MZK03_connection() as conn:
                return search_for_existing_records(
                    conn, title, authors, year, isbn, source="MZK03"
                )

        return await search_with_timeout(
            lambda: services.with_z3950_retry(
                search_MZK03,
                max_retries=3,
                operation_name=f"MZK03 search for '{title}'",
            ),
            timeout=30,
        )

    async def search_loc_async():
        def search_loc():
            with services.get_LOC_connection() as conn:
                return search_for_existing_records_LOC(
                    conn, title, authors, year, source="Library of Congress"
                )

        return await search_with_timeout(
            lambda: services.with_z3950_retry(
                search_loc,
                max_retries=3,
                operation_name=f"LOC search for '{title}'",
            ),
            timeout=30,
        )

    async def search_dnb_async():
        # DNB uses SRU
        return await search_with_timeout(
            lambda: search_for_existing_records_all_DNB(title, authors, year),
            timeout=30,
        )

    async def search_sudoc_async():
        def search_sudoc():
            with services.get_SUDOC_connection() as conn:
                return search_for_existing_records_SUDOC(
                    conn, title, authors, year, source="SUDOC"
                )

        return await search_with_timeout(
            lambda: services.with_z3950_retry(
                search_sudoc,
                max_retries=3,
                operation_name=f"SUDOC search for '{title}'",
            ),
            timeout=30,
        )

    results = await asyncio.gather(
        search_MZK01_async(),
        search_MZK03_async(),
        search_skc_async(),
        search_loc_async(),
        search_dnb_async(),
        search_sudoc_async(),
        return_exceptions=True,
    )

    catalog_names = ["MZK01", "MZK03", "SKC", "LOC", "DNB", "SUDOC"]
    for catalog_name, records in zip(catalog_names, results):
        if isinstance(records, Exception):
            logger.error(f"Error searching {catalog_name}: {records}", exc_info=records)
        elif isinstance(records, list) and records:
            records_list = cast(list[ExistingMARCRecord], records)
            logger.info(f"Found {len(records_list)} records in {catalog_name}")
            all_existing_records.extend(records_list)

    logger.info(
        f"Found {len(all_existing_records)} total existing book records across all catalogs"
    )
    return all_existing_records



def get_info_for_search(
    normalized_title_info: TitleNormalization | None,
    responsible_people: list[ResponsiblePerson],
    extracted_bib_data: BibliographyRecord,
) -> SearchData:
    authors = list(
        filter(
            lambda person: Role.AUTHOR in person.roles,
            responsible_people,
        )
    )
    authors_names = [author.lemmatized_name for author in authors]
    search_title = extracted_bib_data.title
    search_subtitle = extracted_bib_data.subtitle
    if normalized_title_info is not None:
        search_title = normalized_title_info.title
        search_subtitle = normalized_title_info.subtitle
    title = get_title_for_search(search_title, search_subtitle, extracted_bib_data)
    year = extracted_bib_data.year_of_publishing
    isbn = extracted_bib_data.isbn

    return SearchData(authors_names, title, year, isbn)

async def run_record_search(
    workflow_ctx: WorkflowContext,
    services: WorkflowServices,
) -> list[ExistingMARCRecord]:
    search_data = get_info_for_search(
        workflow_ctx.normalized_title_info,
        workflow_ctx.responsible_persons,
        workflow_ctx.raw_extracted_bibliography,
    )
    logger.info(
        f"Searching for existing records: title='{search_data.title}', "
        f"authors={search_data.author_names}, year={search_data.year}, isbn={search_data.isbn}"
    )
    existing_records: list[ExistingMARCRecord] = []
    try:
        existing_records = await search_multiple_catalogues(services, search_data)
        if len(existing_records) == 0:
            search_title = workflow_ctx.raw_extracted_bibliography.title
            search_subtitle = workflow_ctx.raw_extracted_bibliography.subtitle
            if workflow_ctx.normalized_title_info is not None:
                search_title = workflow_ctx.normalized_title_info.title
                search_subtitle = workflow_ctx.normalized_title_info.subtitle

            title_without_subtitle = get_title_for_search(
                search_title,
                search_subtitle,
                workflow_ctx.raw_extracted_bibliography,
                use_subtitle=False,
            )
            if title_without_subtitle and title_without_subtitle != search_data.title:
                logger.info(
                    f"No records found, retrying search without subtitle: title='{title_without_subtitle}'"
                )
                search_data_without_subtitle = SearchData(
                    author_names=search_data.author_names,
                    title=title_without_subtitle,
                    year=search_data.year,
                    isbn=search_data.isbn,
                )
                existing_records = await search_multiple_catalogues(
                    services, search_data_without_subtitle
                )
    except Exception as e:
        logger.error(
            "Catalogue search failed for book %s: %s",
            workflow_ctx.book_id,
            str(e),
            exc_info=True,
        )
    return existing_records



def register(workflow, services: WorkflowServices, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=7))
    async def query_catalogues(input, ctx: Context) -> WorkflowContext:
        logger.info(f"Starting query_catalogues task for book: {input.book_id}")

        workflow_ctx = _parse_workflow_context(ctx, parents)

        existing_records = await run_record_search(workflow_ctx, services)
        if existing_records:
            try:
                async with services.db_session_scope() as db_services:
                    await db_services.book_service.update_existing_records(
                        input.book_id, existing_records, append_records=True
                    )
            except Exception as e:
                logger.error(
                    "Failed to persist existing records for book %s: %s",
                    input.book_id,
                    e,
                    exc_info=True,
                )
                raise

        try:
            await asyncio.to_thread(process_people, workflow_ctx, services)
            logger.info(
                f"Successfully completed query_catalogues task for book: {input.book_id}"
            )
        except Exception as e:
            logger.error(
                f"Failed to complete query_catalogues task for book {input.book_id}: {e}",
                exc_info=True,
            )

        return workflow_ctx

    return query_catalogues
