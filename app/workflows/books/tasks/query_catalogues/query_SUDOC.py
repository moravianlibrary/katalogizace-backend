from PyZ3950 import zoom
from typing import Optional, Dict, Any, Union
import logging

from app.schemas.MARC.records import ExistingMARCRecord
from app.workflows.books.tasks.query_catalogues.z39_50_helpers import (
    _pqf_term,
    build_pqf_author_query,
    build_pqf_title_query,
)


from app.workflows.books.tasks.query_catalogues.format_convertors import (
    parse_raw_record,
)

logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


def build_query_str_SUDOC(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
) -> str:
    query_parts = []
    if title:
        q_title = build_pqf_title_query(title, structure=1, truncation=1)
        if q_title:
            query_parts.append(q_title)
    if authors and any(authors):
        q_author = build_pqf_author_query(authors, 1003, structure=1, truncation=1)
        query_parts.append(q_author)

    if year:
        q_year = _pqf_term(31, str(year), structure=None)
        query_parts.append(q_year)

    if not query_parts:
        logger.warning("No search criteria available")
        return ""

    query_str = query_parts[0]
    for part in query_parts[1:]:
        query_str = f"@and {query_str} {part}"

    return query_str


def search_for_existing_records_SUDOC(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "SUDOC",
) -> list[ExistingMARCRecord]:
    query_str = build_query_str_SUDOC(title, authors, year)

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
            existing_MARC_record = parse_raw_record(raw_data, "utf-8", source=source)
            if existing_MARC_record:
                existing_records.append(existing_MARC_record)

    return existing_records


def search_for_existing_records_SUDOC_paginated(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "SUDOC",
    page: int = 1,
    limit: int = 10,
) -> tuple[list[ExistingMARCRecord], str, int]:
    query_str = build_query_str_SUDOC(title, authors, year)

    query = zoom.Query("PQF", query_str)
    logger.info(f"PQF query ({source}): {query_str}")
    results = []

    try:
        res = connection.search(query)
        logger.info(f"Found: {len(res)} entries in the {source} catalogue")
        total_results = len(res)

        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        if start_idx >= total_results and total_results > 0:
            logger.warning(
                f"Page {page} is out of bounds (total: {total_results}, limit: {limit})"
            )
            return [], query_str, total_results
        if total_results > 0:
            for i in range(start_idx, min(end_idx, total_results)):
                record = res[i]
                raw_data = record.data
                existing_MARC_record = parse_raw_record(
                    raw_data, "utf-8", source=source
                )
                if existing_MARC_record:
                    results.append(existing_MARC_record)

        logger.info(
            f"Returning page {page} with {len(results)} records (total: {total_results})"
        )
        return results, query_str, total_results
    except Exception as e:
        logger.error(f"Error searching {source} for person: {e}")
        return [], query_str, 0


# conn = zoom.Connection("carmin.sudoc.abes.fr", 210)
# conn.databaseName = "abes-z39-public"
# conn.elementSetName = "F"
# from app.workflows.tasks.query_catalogues.z39_50_helpers import (
#     configure_utf8_connection,
# )

# configure_utf8_connection(conn)

# title = "Paris"
# records = search_for_existing_records_SUDOC_paginated(conn, title=title)
# print(f"Found {len(records[0])} records for title '{title}'")
