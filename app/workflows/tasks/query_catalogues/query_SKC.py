from PyZ3950 import zoom
from typing import Optional, Dict, Any, Union
import logging
import pymarc
import unicodedata

from app.schemas.MARC.records import ExistingMARCRecord
from app.workflows.tasks.query_catalogues.z39_50_helpers import (
    _pqf_term,
    build_pqf_author_query,
    build_pqf_title_query,
)

from app.workflows.tasks.query_catalogues.validators import (
    rda_monograph_quality_dict,
)

from app.workflows.tasks.query_catalogues.format_convertors import (
    convert_MARC_dict_to_existing_record_model,
    parse_raw_record,
)

logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


def remove_diacritics(input_str: str) -> str:
    normalized_str = unicodedata.normalize("NFD", input_str)
    return "".join(
        char for char in normalized_str if unicodedata.category(char) != "Mn"
    )


def build_query_str_SKC(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    *,
    title_structure: Optional[int] = 2,
    author_structure: Optional[int] = 6,
    truncation: Optional[int] = 1,
) -> str:
    query_parts = []
    if title:
        q_title = build_pqf_title_query(
            title, structure=title_structure, truncation=truncation
        )
        if q_title:
            query_parts.append(q_title)
    if authors and any(authors):
        q_author = build_pqf_author_query(
            authors,
            1003,
            structure=author_structure,
            truncation=truncation,
        )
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


def _build_skc_query_variants(
    title: Optional[str], authors: Optional[list[str]], year: Optional[int]
) -> list[tuple[str, str]]:
    variants: list[tuple[str, str]] = []

    def _add_variant(name: str, query_str: str):
        if query_str and query_str not in [q for _, q in variants]:
            variants.append((name, query_str))

    _add_variant("strict", build_query_str_SKC(title, authors, year))

    ascii_title = remove_diacritics(title) if title else title
    ascii_authors = (
        [remove_diacritics(author) for author in authors] if authors else []
    )
    _add_variant("strict_ascii", build_query_str_SKC(ascii_title, ascii_authors, year))

    _add_variant(
        "phrase_relaxed",
        build_query_str_SKC(
            title,
            authors,
            year,
            title_structure=1,
            author_structure=1,
            truncation=None,
        ),
    )

    _add_variant(
        "phrase_relaxed_ascii",
        build_query_str_SKC(
            ascii_title,
            ascii_authors,
            year,
            title_structure=1,
            author_structure=1,
            truncation=None,
        ),
    )

    return variants


def _search_skc_with_query_fallback(
    connection: zoom.Connection,
    title: Optional[str],
    authors: Optional[list[str]],
    year: Optional[int],
    source: str = "SKC",
):
    last_exception: Optional[Exception] = None
    variants = _build_skc_query_variants(title, authors, year)

    for variant_name, query_str in variants:
        query = zoom.Query("PQF", query_str)
        logger.info("PQF query (%s/%s): %s", source, variant_name, query_str)
        try:
            res = connection.search(query)
            return res, query_str
        except zoom.Bib1Err as e:
            last_exception = e
            logger.warning(
                "SKC query variant '%s' failed with Bib1Err: %s",
                variant_name,
                e,
            )

    if last_exception:
        raise last_exception
    return [], ""


def validate_isbn(SKC_connection: zoom.Connection, isbn: str) -> bool:
    """
    Validate ISBN by searching the SKC catalog.

    Makes a Z39.50 API call to the SKC catalog to verify the ISBN exists.

    Args:
        isbn: The ISBN to validate (hyphens and spaces will be cleaned)

    Returns:
        bool: True if found in catalog, False otherwise
    """
    logger.info(f"Validating ISBN via NKC catalog: {isbn}")

    try:
        result = search_by_isbn(SKC_connection, isbn)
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

    logger.info("PQF query (SKC by ISBN): %s", q_isbn)

    try:
        res = connection.search(query)
        logger.info(f"Found {len(res)} entries in SKC catalogue for ISBN {isbn}")

        record_quality_list = []
        record_dicts = []

        if len(res) > 0:
            for i in range(len(res)):
                record = res[i]
                raw_data = record.data
                raw_data = raw_data.encode("latin-1")
                record = pymarc.Record(data=raw_data)  # type: ignore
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


def search_for_existing_records_SKC(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    isbn: Optional[str] = None,
    source: str = "SKC",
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
                    source="SKC",
                    record_assessment_score=quality_assessment.score,
                )
                records.append(existing_MARC_record)
        if records:
            logger.info(
                f"Found {len(records)} existing records by ISBN {isbn}, skipping further search."
            )
            return records

    res, query_str = _search_skc_with_query_fallback(
        connection, title, authors, year, source=source
    )

    logger.info(f"Found {len(res)} entries in the SKC catalogue")

    existing_records = []
    if len(res) > 0:
        for i in range(len(res)):
            record = res[i]
            raw_data = record.data
            existing_MARC_record = parse_raw_record(raw_data, "latin-1", source=source)
            if existing_MARC_record:
                existing_records.append(existing_MARC_record)

    return existing_records


def search_for_existing_records_SKC_paginated(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "SKC",
    page: int = 1,
    limit: int = 10,
) -> tuple[list[ExistingMARCRecord], str, int]:
    # - fetch records for the requested page
    # - return records, query_str, total_results

    query_str = build_query_str_SKC(title, authors, year)
    results = []

    try:
        res, query_str = _search_skc_with_query_fallback(
            connection, title, authors, year, source=source
        )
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


def search_SKC_by_SYS(
    connection: zoom.Connection, record_SYS: str
) -> Optional[ExistingMARCRecord]:
    """Search SKC catalog by record SYS (998).
    SKC does not support searching by record ID (001).
    """
    query_str = (
        f"@attr 1=1032 {record_SYS}"  # 1=1032 is for system control number SYS (998)
    )
    query = zoom.Query("PQF", query_str)
    logger.info(f"PQF query (SKC by record SYS): {query_str}")
    print(query_str)

    try:
        res = connection.search(query)
        logger.info(
            f"Found {len(res)} entries in SKC catalogue for record SYS {record_SYS}"
        )

        if len(res) > 0:
            record = res[0]
            raw_data = record.data
            existing_MARC_record = parse_raw_record(raw_data, "latin-1", source="SKC")
            return existing_MARC_record

        return None

    except Exception as e:
        logger.error(f"Error searching by record SYS {record_SYS}: {e}")
        return None


# conn = zoom.Connection("aleph.nkp.cz", 9991)
# conn.databaseName = "SKC"

# from app.workflows.tasks.query_catalogues.z39_50_helpers import (
#     configure_utf8_connection,
# )

# configure_utf8_connection(conn)

# record = search_SKC_by_SYS(conn, "003889800")
# print(record)
