from PyZ3950 import zoom
from typing import Dict, Any, Optional, Union
import logging
import unicodedata
from shared.models.marc.records import ExistingMarcRecord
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


def search_for_existing_records(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "Library of Congress (LCDB)",
) -> list[ExistingMarcRecord]:
    # Remove diacritics for LC searches - LC Z39.50 requires ASCII queries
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
        return []

    query_str = query_parts[0]
    for part in query_parts[1:]:
        query_str = f"@and {query_str} {part}"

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
            existing_marc_record = parse_raw_record(raw_data, "latin-1", source=source)
            if existing_marc_record:
                existing_records.append(existing_marc_record)

    return existing_records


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
