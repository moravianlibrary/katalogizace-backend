from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import cast

from app.schemas.workflow.title_normalization import TitleNormalization
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.catalogues.authority import Role, ResponsiblePerson
from app.schemas.workflow.context import WorkflowContext
from app.workflows.workflow_services import WorkflowServices
from app.schemas.MARC.records import ExistingMARCRecord
import logging

import asyncio
from app.catalogue.query_SUDOC import (
    search_for_existing_records_SUDOC,
)
from app.catalogue.query_records_caslin import search_for_existing_records
from app.catalogue.query_LOC import search_for_existing_records_LOC
from app.catalogue.query_SRU import search_for_existing_records_all_SRU


LEV_MIN = 0.65
BIRTH_BUFFER = 10

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class SearchData:
    author_names: list[str]
    title: str | None
    year: int | None
    isbn: str | None


class SearchCatalogue(str, Enum):
    MZK01 = "MZK01"
    MZK03 = "MZK03"
    SKC = "SKC"
    LOC = "LOC"
    RSL01 = "RSL01"
    DNB = "DNB"
    BL = "BL" # British Library
    MIT = "MIT"
    SUDOC = "SUDOC"
    MOKKA = "MOKKA"
    BNE = "BNE" # Biblioteca Nacional de España
    BN = "BN" # Biblioteka Narodowa (Polish National Library)
    SWISSOVERY = "SWISSOVERY"
    OXFORD = "OXFORD"
    SBN = "SBN" # Servizio Bibliotecario Nazionale (Italian National Library Service)
    OBV = "OBV" # Austrian Library Network (OBVSG - Österreichischer Bibliothekenverbund und Service-Gesellschaft)



CatalogueSearchFn = Callable[
    [WorkflowServices, SearchData], Awaitable[list[ExistingMARCRecord]]
]


@dataclass(frozen=True)
class CatalogueSearchSpec:
    name: SearchCatalogue
    search: CatalogueSearchFn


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


async def search_skc_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    title, authors, year, isbn = (
        search_data.title,
        search_data.author_names,
        search_data.year,
        search_data.isbn,
    )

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


async def search_mzk01_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    title, authors, year, isbn = (
        search_data.title,
        search_data.author_names,
        search_data.year,
        search_data.isbn,
    )

    def search_mzk01():
        with services.get_MZK01_connection() as conn:
            return search_for_existing_records(
                conn, title, authors, year, isbn, source="MZK01"
            )

    return await search_with_timeout(
        lambda: services.with_z3950_retry(
            search_mzk01,
            max_retries=3,
            operation_name=f"MZK01 search for '{title}'",
        ),
        timeout=30,
    )


async def search_mzk03_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    title, authors, year, isbn = (
        search_data.title,
        search_data.author_names,
        search_data.year,
        search_data.isbn,
    )

    def search_mzk03():
        with services.get_MZK03_connection() as conn:
            return search_for_existing_records(
                conn, title, authors, year, isbn, source="MZK03"
            )

    return await search_with_timeout(
        lambda: services.with_z3950_retry(
            search_mzk03,
            max_retries=3,
            operation_name=f"MZK03 search for '{title}'",
        ),
        timeout=30,
    )


async def search_loc_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    title, authors, year = (
        search_data.title,
        search_data.author_names,
        search_data.year,
    )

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


async def search_rsl_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    title, authors, year = (
        search_data.title,
        search_data.author_names,
        search_data.year,
    )

    def search_rsl():
        with services.get_RSL_connection() as conn:
            return search_for_existing_records(
                conn, title, authors, year, source="RSL01"
            )

    return await search_with_timeout(
        lambda: services.with_z3950_retry(
            search_rsl,
            max_retries=3,
            operation_name=f"RSL01 search for {title}",
        )
    )

async def search_sbn_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    title, authors, year = (
        search_data.title,
        search_data.author_names,
        search_data.year,
    )

    def search_sbn():
        with services.get_SBN_connection() as conn:
            return search_for_existing_records(
                conn, title, authors, year, source="SBN (Servizio Bibliotecario Nazionale - Italian National Library Service)"
            )

    return await search_with_timeout(
        lambda: services.with_z3950_retry(
            search_sbn,
            max_retries=3,
            operation_name=f"RSL01 search for {title}",
        )
    )

async def search_mokka_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    title, authors, year = (
        search_data.title,
        search_data.author_names,
        search_data.year,
    )

    def search_mokka():
        with services.get_MOKKA_connection() as conn:
            return search_for_existing_records(
                conn, title, authors, year, source="Hungarian Common Catalogue (MOKKA)"
            )

    return await search_with_timeout(
        lambda: services.with_z3950_retry(
            search_mokka,
            max_retries=3,
            operation_name=f"MOKKA search for {title}",
        )
    )



async def search_dnb_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    # DNB uses SRU.
    return await search_with_timeout(
        lambda: search_for_existing_records_all_SRU(
            search_data.title,
            search_data.author_names,
            search_data.year,
            source="DNB",
            base_url="https://services.dnb.de/sru/dnb"
        ),
        timeout=30,
    )

async def search_obv_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:

    return await search_with_timeout(
        lambda: search_for_existing_records_all_SRU(
            search_data.title,
            search_data.author_names,
            search_data.year,
            source="Austrian Library Network (OBVSG)",
            base_url="https://services.obvsg.at/sru/OBV-LIT",
            version="1.2",
            record_schema="marcxml",
            title_index="alma.title",
            creator_index="alma.creator",
            date_index="alma.main_pub_date",
            records_limit=20,
        ),
        timeout=30,
    )



async def search_bne_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:

    return await search_with_timeout(
        lambda: search_for_existing_records_all_SRU(
            search_data.title,
            search_data.author_names,
            search_data.year,
            source="National Library of Spain (BNE)",
            base_url="https://bne.alma.exlibrisgroup.com/view/sru/34BNE_INST",
            version="1.2",
            record_schema="marcxml",
            title_index="alma.title",
            creator_index="alma.creator",
            date_index="alma.main_pub_date",
            records_limit=20,
        ),
        timeout=30,
    )

async def search_bn_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:

    return await search_with_timeout(
        lambda: search_for_existing_records_all_SRU(
            search_data.title,
            search_data.author_names,
            search_data.year,
            source="Polish National Library (BN)",
            base_url="https://bn-nl.alma.exlibrisgroup.com/view/sru/48OMNIS_NLOP",
            version="1.2",
            record_schema="marcxml",
            title_index="alma.title",
            creator_index="alma.creator",
            date_index="alma.main_pub_date",
            records_limit=20,
        ),
        timeout=30,
    )


async def search_swisscovery_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:

    return await search_with_timeout(
        lambda: search_for_existing_records_all_SRU(
            search_data.title,
            search_data.author_names,
            search_data.year,
            source="Swisscovery",
            base_url="https://swisscovery.slsp.ch/view/sru/41SLSP_NETWORK?",
            version="1.2",
            record_schema="marcxml",
            title_index="alma.title",
            creator_index="alma.creator",
            date_index="alma.main_pub_date",
            records_limit=20,
        ),
        timeout=30,
    )


async def search_oxford_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:

    return await search_with_timeout(
        lambda: search_for_existing_records_all_SRU(
            search_data.title,
            search_data.author_names,
            search_data.year,
            source="Oxford University Libraries",
            base_url="https://oxford.alma.exlibrisgroup.com/view/sru/44OXF_INST",
            version="1.2",
            record_schema="marcxml",
            title_index="alma.title",
            creator_index="alma.creator",
            date_index="alma.main_pub_date",
            records_limit=20,
        ),
        timeout=30,
    )




async def search_british_library_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    # British Library exposes Alma SRU with Alma indexes and marcxml records.
    return await search_with_timeout(
        lambda: search_for_existing_records_all_SRU(
            search_data.title,
            search_data.author_names,
            search_data.year,
            source="British Library Integrated Catalogue",
            base_url="https://eu06.alma.exlibrisgroup.com/view/sru/44BL_MAIN",
            version="1.2",
            record_schema="marcxml",
            title_index="alma.title",
            creator_index="alma.creator",
            date_index="alma.main_pub_date",
            records_limit=20,
        ),
        timeout=30,
    )

async def search_MIT_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    # MIT exposes Alma SRU with Alma indexes and marcxml records.
    return await search_with_timeout(
        lambda: search_for_existing_records_all_SRU(
            search_data.title,
            search_data.author_names,
            search_data.year,
            source="MIT",
            base_url="https://mit.alma.exlibrisgroup.com/view/sru/01MIT_INST",
            version="1.2",
            record_schema="marcxml",
            title_index="alma.title",
            creator_index="alma.creator",
            date_index="alma.main_pub_date",
            records_limit=20,
        ),
        timeout=30,
    )



async def search_sudoc_async(
    services: WorkflowServices,
    search_data: SearchData,
) -> list[ExistingMARCRecord]:
    title, authors, year = (
        search_data.title,
        search_data.author_names,
        search_data.year,
    )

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


CATALOGUE_SEARCH_SPECS: dict[SearchCatalogue, CatalogueSearchSpec] = {
    SearchCatalogue.MZK01: CatalogueSearchSpec(
        SearchCatalogue.MZK01, search_mzk01_async
    ),
    SearchCatalogue.MZK03: CatalogueSearchSpec(
        SearchCatalogue.MZK03, search_mzk03_async
    ),
    SearchCatalogue.SKC: CatalogueSearchSpec(SearchCatalogue.SKC, search_skc_async),
    SearchCatalogue.LOC: CatalogueSearchSpec(SearchCatalogue.LOC, search_loc_async),
    SearchCatalogue.RSL01: CatalogueSearchSpec(SearchCatalogue.RSL01, search_rsl_async),
    SearchCatalogue.DNB: CatalogueSearchSpec(SearchCatalogue.DNB, search_dnb_async),
    SearchCatalogue.BL: CatalogueSearchSpec(SearchCatalogue.BL, search_british_library_async),
    SearchCatalogue.MIT: CatalogueSearchSpec(SearchCatalogue.MIT, search_MIT_async),
    SearchCatalogue.SUDOC: CatalogueSearchSpec(
        SearchCatalogue.SUDOC, search_sudoc_async
    ),
    SearchCatalogue.MOKKA: CatalogueSearchSpec(SearchCatalogue.MOKKA, search_mokka_async),
    SearchCatalogue.BNE: CatalogueSearchSpec(SearchCatalogue.BNE, search_bne_async),
    SearchCatalogue.BN: CatalogueSearchSpec(SearchCatalogue.BN, search_bn_async),
    SearchCatalogue.SWISSOVERY: CatalogueSearchSpec(SearchCatalogue.SWISSOVERY, search_swisscovery_async),
    SearchCatalogue.OXFORD: CatalogueSearchSpec(SearchCatalogue.OXFORD, search_oxford_async),
    SearchCatalogue.SBN: CatalogueSearchSpec(SearchCatalogue.SBN, search_sbn_async),
    SearchCatalogue.OBV: CatalogueSearchSpec(SearchCatalogue.OBV, search_obv_async),

}

DEFAULT_SEARCH_CATALOGUES = (
    SearchCatalogue.MZK01,
    SearchCatalogue.MZK03,
    SearchCatalogue.SKC,
    SearchCatalogue.LOC,
    SearchCatalogue.RSL01,
    SearchCatalogue.DNB,
    SearchCatalogue.BL,
    SearchCatalogue.MIT,
    SearchCatalogue.SUDOC,
    SearchCatalogue.MOKKA,
    SearchCatalogue.BNE,
    SearchCatalogue.BN,
    SearchCatalogue.SWISSOVERY,
    SearchCatalogue.OXFORD,
    SearchCatalogue.SBN,
    SearchCatalogue.OBV,
)


def _resolve_catalogue_search_specs(
    catalogues: Iterable[SearchCatalogue],
) -> list[CatalogueSearchSpec]:
    return [
        CATALOGUE_SEARCH_SPECS[SearchCatalogue(catalogue)] for catalogue in catalogues
    ]


async def search_multiple_catalogues(
    services: WorkflowServices,
    search_data: SearchData,
    catalogues: Iterable[SearchCatalogue] = DEFAULT_SEARCH_CATALOGUES,
) -> list[ExistingMARCRecord]:
    """
    Search for existing records across selected library catalogs concurrently.

    Args:
        services: WorkflowServices instance with Z39.50 connections
        search_data: Normalized bibliographic data to search by
        catalogues: Catalogue identifiers to search. Defaults to all supported catalogues.

    Returns:
        List of all matching records from all searched catalogues
    """
    all_existing_records: list[ExistingMARCRecord] = []
    search_specs = _resolve_catalogue_search_specs(catalogues)

    results = await asyncio.gather(
        *(spec.search(services, search_data) for spec in search_specs),
        return_exceptions=True,
    )

    for spec, records in zip(search_specs, results):
        if isinstance(records, Exception):
            logger.error(
                f"Error searching {spec.name.value}: {records}", exc_info=records
            )
        elif isinstance(records, list) and records:
            records_list = cast(list[ExistingMARCRecord], records)
            logger.info(f"Found {len(records_list)} records in {spec.name.value}")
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
    year = extracted_bib_data.first_year_of_publishing()
    isbn = extracted_bib_data.isbn

    return SearchData(authors_names, title, year, isbn)

async def run_record_search(
    workflow_ctx: WorkflowContext,
    services: WorkflowServices,
    catalogues: Iterable[SearchCatalogue] = DEFAULT_SEARCH_CATALOGUES,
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
        existing_records = await search_multiple_catalogues(services, search_data, catalogues=catalogues)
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
            logger.info(
                f"No records found, retrying search without subtitle: title='{title_without_subtitle}' and year"
            )
            search_data_without_subtitle = SearchData(
                author_names=search_data.author_names,
                title=title_without_subtitle,
                year=None,
                isbn=search_data.isbn,
            )
            print(search_data_without_subtitle)
            existing_records = await search_multiple_catalogues(
                services, search_data_without_subtitle, catalogues=catalogues
            )
    except Exception as e:
        logger.error(
            "Catalogue search failed for book %s: %s",
            workflow_ctx.book_id,
            str(e),
            exc_info=True,
        )
    return existing_records
