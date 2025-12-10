from PyZ3950 import zoom
from typing import Dict, Any, Optional, Union
import logging
import unicodedata
from shared.models.MARC.records import ExistingMARCRecord
from shared.workflows.tasks.query_catalogues.z39_50_helpers import (
    _pqf_term,
    build_pqf_author_query,
    build_pqf_title_query,
)
from shared.workflows.tasks.query_catalogues.format_convertors import parse_raw_record


logger = logging.getLogger(__name__)


def remove_diacritics(input_str: str) -> str:
    normalized_str = unicodedata.normalize("NFD", input_str)
    return "".join(
        char for char in normalized_str if unicodedata.category(char) != "Mn"
    )


FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


def build_query_str_LOC(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
) -> str:
    if title:
        title = remove_diacritics(title)
    if authors:
        authors = [remove_diacritics(author) for author in authors]

    query_parts = []
    if title:
        q_title = build_pqf_title_query(title, structure=1)
        if q_title:
            query_parts.append(q_title)

    if authors:
        q_author = build_pqf_author_query(authors, use_attribute=1003, structure=1)
        if q_author:
            query_parts.append(q_author)

    if year:
        q_year = _pqf_term(use=31, term=year)
        query_parts.append(q_year)

    if not query_parts:
        logger.warning("No search criteria available")
        return ""

    query_str = query_parts[0]
    for part in query_parts[1:]:
        query_str = f"@and {query_str} {part}"

    return query_str


def search_for_existing_records_LOC(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "Library of Congress (LCDB)",
) -> list[ExistingMARCRecord]:
    # Remove diacritics for LC searches - LC Z39.50 requires ASCII queries

    query_str = build_query_str_LOC(title, authors, year)

    existing_records = []

    query = zoom.Query("PQF", query_str)
    logger.info(f"PQF query ({source}): %s", query_str)

    res = connection.search(query)

    logger.info(f"Found {len(res)} entries in the {source} catalogue")

    existing_records = []
    if len(res) > 0:
        for i in range(len(res)):
            record = res[i]
            raw_data = record.data
            existing_MARC_record = parse_raw_record(raw_data, "latin-1", source=source)
            if existing_MARC_record:
                existing_records.append(existing_MARC_record)

    return existing_records


def search_for_existing_records_LOC_paginated(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "Library of Congress (LCDB)",
    page: int = 1,
    limit: int = 10,
) -> tuple[list[ExistingMARCRecord], str, int]:
    # - fetch records for the requested page
    # - return records, query_str, total_results

    # Remove diacritics for LC searches - LC Z39.50 requires ASCII queries
    query_str = build_query_str_LOC(title, authors, year)

    query = zoom.Query("PQF", query_str)
    logger.info(f"PQF query ({source}): %s", query_str)

    res = connection.search(query)

    logger.info(f"Found {len(res)} entries in the {source} catalogue")

    results = []

    try:
        res = connection.search(query)
        logger.info(f"Found {len(res)} entries in the {source} catalogue")
        total_results = len(res)

        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        if start_idx >= total_results and total_results > 0:
            logger.warning(
                f"Requested page {page} exceeds total results. No records returned."
            )
            return [], query_str, total_results
        if total_results > 0:
            for i in range(start_idx, min(end_idx, total_results)):
                record = res[i]
                raw_data = record.data
                record_model = parse_raw_record(
                    raw_data, "latin-1", do_quality_assessment=False, source=source
                )
                if record_model:
                    results.append(record_model)
    except Exception as e:
        logger.error(f"Error during LOC paginated search: {e}")
        return [], query_str, 0

    return results, query_str, total_results


# conn = zoom.Connection("lx2.loc.gov", 210)
# conn.databaseName = "LCDB"
# conn.elementSetName = "F"
# from shared.workflows.tasks.query_catalogues.z39_50_helpers import (
#     configure_utf8_connection,
# )

# configure_utf8_connection(conn)

# title = "Babička Obrazy venkovského života"
# records = search_for_existing_records(
#     conn, title=title, authors=["Božena Němcová"], year=1855, source="LC"
# )
