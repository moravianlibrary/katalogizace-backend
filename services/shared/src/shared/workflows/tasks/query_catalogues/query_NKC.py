from PyZ3950 import zoom
from typing import Optional, Dict, Any, Union
import logging
import pyMARC

from shared.models.MARC.records import ExistingMARCRecord
from shared.workflows.tasks.query_catalogues.z39_50_helpers import (
    _pqf_term,
    build_pqf_author_query,
    build_pqf_title_query,
)

from shared.workflows.tasks.query_catalogues.validators import (
    rda_monograph_quality_dict,
)

from shared.workflows.tasks.query_catalogues.format_convertors import (
    convert_MARC_dict_to_existing_record_model,
    parse_raw_record,
)

logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


def build_query_str_NKC(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
) -> str:
    query_parts = []
    if title:
        q_title = build_pqf_title_query(title, structure=2, truncation=1)
        if q_title:
            query_parts.append(q_title)
    if authors and any(authors):
        q_author = build_pqf_author_query(authors, 1003, structure=6, truncation=1)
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


def validate_isbn(NKC_connection: zoom.Connection, isbn: str) -> bool:
    """
    Validate ISBN by searching the NKC catalog.

    Makes a Z39.50 API call to the NKC catalog to verify the ISBN exists.

    Args:
        isbn: The ISBN to validate (hyphens and spaces will be cleaned)

    Returns:
        bool: True if found in catalog, False otherwise
    """
    logger.info(f"Validating ISBN via NKC catalog: {isbn}")

    try:
        result = search_by_isbn(NKC_connection, isbn)
        is_valid = bool(result)

        if is_valid:
            logger.info(f"ISBN {isbn} validated successfully via catalog")
        else:
            logger.warning(f"ISBN {isbn} not found in catalog")

        return is_valid

    except Exception as e:
        logger.error(
            f"ISBN validation failed for {isbn} with error: {e}", exc_info=True
        )
        return False


def search_by_isbn(connection: zoom.Connection, isbn: str):
    """Search NKC catalog by ISBN."""
    clean_isbn = isbn.replace("-", "").replace(" ", "")

    q_isbn = _pqf_term(7, clean_isbn)  # @attr 1=7 is for ISBN
    query = zoom.Query("PQF", q_isbn)

    logger.info("PQF query (NKC by ISBN): %s", q_isbn)

    try:
        res = connection.search(query)
        logger.info(f"Found {len(res)} entries in NKC catalogue for ISBN {isbn}")

        record_quality_list = []
        record_dicts = []

        if len(res) > 0:
            for i in range(len(res)):
                record = res[i]
                raw_data = record.data
                raw_data = raw_data.encode("latin-1")
                record = pyMARC.Record(data=raw_data)  # type: ignore
                record_dict = record.as_dict()
                record_dicts.append(record_dict)
                quality_assessment = rda_monograph_quality_dict(record_dict)
                record_quality_list.append(quality_assessment)

        return record_quality_list, record_dicts

    except Exception as e:
        logger.error(f"Error searching by ISBN {isbn}: {e}")
        return [], []
    # finally:
    #     connection.close()


def search_for_existing_records_NKC(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    isbn: Optional[str] = None,
    source: str = "NKC",
) -> list[ExistingMARCRecord]:
    # Try ISBN search first if available
    if isbn:
        logger.info(f"Searching by ISBN: {isbn}")
        records = []
        isbn_record_quality_assessment, isbn_record_dict = search_by_isbn(
            connection, isbn
        )
        for quality_assessment, record_dict in zip(
            isbn_record_quality_assessment, isbn_record_dict
        ):
            if quality_assessment and record_dict:
                existing_MARC_record = convert_MARC_dict_to_existing_record_model(
                    record_dict,
                    quality_assessment.record_id,
                    source="NKC",
                    record_assessment_score=quality_assessment.score,
                )
                records.append(existing_MARC_record)
        if records:
            logger.info(
                f"Found {len(records)} existing records by ISBN {isbn}, skipping further search."
            )
            return records

    query_str = build_query_str_NKC(title, authors, year)

    query = zoom.Query("PQF", query_str)
    logger.info("PQF query (NKC): %s", query_str)

    res = connection.search(query)

    logger.info(f"Found {len(res)} entries in the NKC catalogue")

    existing_records = []
    if len(res) > 0:
        for i in range(len(res)):
            record = res[i]
            raw_data = record.data
            existing_MARC_record = parse_raw_record(raw_data, "latin-1", source=source)
            if existing_MARC_record:
                existing_records.append(existing_MARC_record)

    return existing_records


def search_for_existing_records_NKC_paginated(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "NKC",
    page: int = 1,
    limit: int = 10,
) -> tuple[list[ExistingMARCRecord], str, int]:
    # - fetch records for the requested page
    # - return records, query_str, total_results

    query_str = build_query_str_NKC(title, authors, year)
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
                    raw_data, "latin-1", source=source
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


def search_NKC_by_record_id(
    connection: zoom.Connection, record_id: str
) -> Optional[ExistingMARCRecord]:
    query_str = f"@attr 1=12 {record_id}"  # 1=12 is for record ID (001)
    query = zoom.Query("PQF", query_str)
    logger.info(f"PQF query (NKC by record ID): {query_str}")

    try:
        res = connection.search(query)
        logger.info(
            f"Found {len(res)} entries in NKC catalogue for record ID {record_id}"
        )

        if len(res) > 0:
            record = res[0]
            raw_data = record.data
            existing_MARC_record = parse_raw_record(raw_data, "latin-1", source="NKC")
            return existing_MARC_record

        return None

    except Exception as e:
        logger.error(f"Error searching by record ID {record_id}: {e}")
        return None


# conn = zoom.Connection("aleph.nkp.cz", 9991)
# conn.databaseName = "NKC"

# from shared.workflows.tasks.query_catalogues.z39_50_helpers import (
#     configure_utf8_connection,
# )

# configure_utf8_connection(conn)

# print(
#     search_for_existing_records_NKC(
#         conn, title="Devadesát devět dědečků a jedna babička"
#     )
# )

# print(search_NKC_by_record_ID(conn, "cpz20172877611"))
