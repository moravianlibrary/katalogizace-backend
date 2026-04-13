from PyZ3950 import oids, pqf, z3950, zoom
from typing import Dict, Any, List, Optional, Union, Tuple
import logging
from app.schemas.catalogues.z3950 import AUTAttribute

import Levenshtein
from app.schemas.MARC.records import ExistingMARCRecord
from app.workflows.helpers.name_converter import NameConverter
from app.workflows.books.tasks.query_catalogues.z39_50_helpers import (
    _pqf_term,
)

from app.workflows.books.tasks.query_catalogues.format_convertors import (
    parse_raw_record,
)

logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]

_HONORIFICS = {
    "dr.",
    "doc.",
    "mgr.",
    "ing.",
    "prof.",
    "phdr.",
    "ph.d.",
    "thdr.",
    "rndr.",
}

# https://autority.nkp.cz/kooperace/identifikacni-cislo-autority
# Zaznamy s ID s temito prefixy nejsou jmenne autority ale napr. vecne, unifikovane nazvy apod.
AUTHORITY_ID_PREFIX_TO_SKIP = ["aun", "fd", "ge", "ch", "kon", "ph", "pm", "sk", "unn"]


year_pattern = r"\d{4}"


def _strip_honorifics(name: str) -> str:
    parts = [
        p
        for p in name.replace(",", " ").split()
        if p.lower().strip(".") not in _HONORIFICS
    ]
    return " ".join(parts).strip()


def _build_rpn_boolean_tree(
    nodes: list[tuple[str, object]], operator: str
) -> tuple[str, object]:
    """Build left-associated boolean tree over RPN nodes."""
    if not nodes:
        raise ValueError("nodes must not be empty")
    root = nodes[0]
    for node in nodes[1:]:
        op = z3950.RpnRpnOp()
        op.op = (operator, None)
        op.rpn1 = root
        op.rpn2 = node
        root = ("rpnRpnOp", op)
    return root


def _build_query_excluding_id_prefixes(
    base_query_str: str, id_prefixes_to_exclude: Optional[list[str]]
) -> zoom.Query:
    """
    Build an RPN query equivalent to:
      base_query AND-NOT (id_prefix_1 OR id_prefix_2 OR ...)

    Uses manual RPN composition because this PyZ3950 build parses '@not' as
    'and-not', while encoder expects operator arm 'and_not'.
    """
    if not id_prefixes_to_exclude:
        return zoom.Query("PQF", base_query_str)

    normalized_prefixes = [p.strip() for p in id_prefixes_to_exclude if p.strip()]
    if not normalized_prefixes:
        return zoom.Query("PQF", base_query_str)

    base_rpn = pqf.parse(base_query_str)[1].rpn
    exclude_nodes = []
    for prefix in normalized_prefixes:
        q_prefix = _pqf_term(12, prefix, structure=2, truncation=1)
        exclude_nodes.append(pqf.parse(q_prefix)[1].rpn)

    exclude_tree = _build_rpn_boolean_tree(exclude_nodes, "or")
    and_not = z3950.RpnRpnOp()
    and_not.op = ("and_not", None)
    and_not.rpn1 = base_rpn
    and_not.rpn2 = exclude_tree

    combined_rpn = z3950.RPNQuery()
    combined_rpn.attributeSet = oids.Z3950_ATTRS_BIB1_ov
    combined_rpn.rpn = ("rpnRpnOp", and_not)

    query = zoom.Query("PQF", base_query_str)
    query.typ = "RPN"
    query.query = ("type_1", combined_rpn)
    return query


def filter_people_records_100_a(
    records: list[ExistingMARCRecord],
    query: str,
    min_levenshtein_sim: float = 0.75,
    use_inverted_name: bool = True,
) -> list[ExistingMARCRecord]:
    passing_records = []
    for record in records:
        if min_levenshtein_sim <= 0.0:
            passing_records.append(record)
            continue
        for field in record.data_fields:
            if field.tag == "100":
                for subfield in field.subfields:
                    if subfield.code == "a":
                        name_a = subfield.value
                        lev_sim = Levenshtein.ratio(name_a.lower(), query.lower())
                        sims = [lev_sim]
                        if use_inverted_name:
                            inverted_name = NameConverter.to_inverted_form(name_a)
                            lev_sim_inverted = Levenshtein.ratio(
                                inverted_name.lower(), query.lower()
                            )
                            sims.append(lev_sim_inverted)
                        if max(sims) >= min_levenshtein_sim:
                            passing_records.append(record)

    return passing_records


def search_aut_by_id(
    connection: zoom.Connection, record_id: str, source: str = "AUT"
) -> Optional[ExistingMARCRecord]:
    q_id = _pqf_term(12, record_id)
    query = zoom.Query("PQF", q_id)

    logger.info("PQF query (AUT by ID): %s", q_id)

    try:
        res = connection.search(query)
        logger.info(
            f"Found {len(res)} authority record(s) with ID {record_id} in the AUT catalogue"
        )

        if len(res) > 0:
            record = res[0]
            raw_data = record.data
            record_model = parse_raw_record(
                raw_data, "latin-1", do_quality_assessment=False, source=source
            )
            return record_model

        else:
            return None

    except Exception as e:
        logger.error(f"Error searching AUT by ID {record_id}: {e}")
        return None
    # finally:
    #     connection.close()


def search_aut_generic(
    connection: zoom.Connection,
    queries: Optional[List[Tuple[Union[AUTAttribute, int], str]]] = None,
    page: int = 1,
    limit: int = 100,
    source: str = "AUT",
) -> tuple[list[ExistingMARCRecord], str, int]:
    """
    Generic search in the AUT catalogue using Z39.50 attributes.

    Supports both single and multiple attribute-value searches with AND logic.

    Args:
        queries: List of (attribute, term) tuples for multiple searches combined with AND
                 Example: [(AUTAttribute.PERSONAL_NAME, "Čapek"), (AUTAttribute.CHRONOLOGICAL_DATA, "1890")]
        page: Page number (1-indexed)
        limit: Maximum number of records to return per page

    Returns:
        Tuple of (list of matching records, query string used, total count of results)

    Examples:
        # Multiple attributes with AND logic
        search_aut_generic(queries=[
            (AUTAttribute.PERSONAL_NAME, "Čapek"),
            (AUTAttribute.CHRONOLOGICAL_DATA, "1890")
        ], page=1, limit=20)
    """

    results = []
    query_str = ""

    if queries:
        if len(queries) == 1:
            attr, term = queries[0]
            attr_val = attr.value if isinstance(attr, AUTAttribute) else attr
            query_str = _pqf_term(attr_val, term)
        else:
            # Build nested @and structure for multiple queries
            # For 2 queries: @and query1 query2
            # For 3+ queries: @and (@and query1 query2) query3, etc.
            query_parts = []
            for attr, term in queries:
                attr_val = attr.value if isinstance(attr, AUTAttribute) else attr
                query_parts.append(_pqf_term(attr_val, term))

            if len(query_parts) == 2:
                query_str = f"@and {query_parts[0]} {query_parts[1]}"
            else:
                query_str = f"@and {query_parts[0]} {query_parts[1]}"
                for part in query_parts[2:]:
                    query_str = f"@and {query_str} {part}"
    else:
        raise ValueError(
            "Must provide either (query_term and attribute) or queries parameter"
        )

    query = zoom.Query("PQF", query_str)
    logger.info(f"PQF query (AUT generic): {query_str}")

    try:
        res = connection.search(query)
        total_results = len(res)
        logger.info(f"Found {total_results} entries in the AUT catalogue")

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
                raw_data = raw_data.encode("latin-1")
                record_model = parse_raw_record(
                    raw_data, "latin-1", do_quality_assessment=False, source=source
                )
                if record_model:
                    results.append(record_model)

        logger.info(
            f"Returning page {page} with {len(results)} records (total: {total_results})"
        )
        return results, query_str, total_results

    except Exception as e:
        logger.error(f"Error searching AUT: {e}")
        return [], query_str, 0
    # finally:
    #     conn.close()


def search_for_person_AUT(
    connection: zoom.Connection,
    person_name: str,
    or_surname: bool = False,
    or_inverted: bool = True,
) -> tuple[list[ExistingMARCRecord], str]:
    page_num = 1
    person_name = (
        person_name.strip().replace(",", "").replace(".", "")
    )  # remove punctuation for abbreviated names "Náhlovská T." -> "Náhlovská T" -> better matching
    _, query_str, total_results = search_for_person_AUT_paginated(
        connection, person_name, or_surname, page=page_num, limit=0
    )

    fetched_records = []

    if total_results == 0:
        return fetched_records, query_str

    remaining_results, _, _ = search_for_person_AUT_paginated(
        connection,
        person_name,
        or_surname,
        page=page_num,
        limit=total_results,
        or_inverted=or_inverted,
    )

    fetched_records.extend(remaining_results)

    return fetched_records, query_str


def search_for_person_AUT_paginated(
    connection: zoom.Connection,
    person_name: str,
    or_surname: bool = False,
    or_inverted: bool = True,
    page: int = 1,
    limit: int = 100,
    exclude_prefixes_serverside: bool = False,
    id_prefixes_to_exclude: List[str] = AUTHORITY_ID_PREFIX_TO_SKIP,
    source: str = "AUT",
) -> tuple[list[ExistingMARCRecord], str, int]:
    results = []
    query_str = None

    q_person_whole_name = _strip_honorifics(person_name)
    q_person_surname = person_name.split(" ")[-1]
    if or_surname:
        q_full = _pqf_term(1003, q_person_whole_name, structure=1, truncation=1)
        q_surname = _pqf_term(1003, q_person_surname, structure=1, truncation=1)
        query_str = f"@or {q_full} {q_surname}"
    elif or_inverted:
        q_person_inverted = NameConverter.to_inverted_form(q_person_whole_name)
        q_normal = _pqf_term(1003, q_person_whole_name, structure=1, truncation=1)
        q_inverted = _pqf_term(1003, q_person_inverted, structure=1, truncation=1)
        query_str = f"@or {q_normal} {q_inverted}"
    else:
        query_str = _pqf_term(1003, q_person_whole_name, structure=1, truncation=1)

    if exclude_prefixes_serverside:
        query = _build_query_excluding_id_prefixes(
            query_str, AUTHORITY_ID_PREFIX_TO_SKIP
        )
    else:
        query = zoom.Query("PQF", query_str)

    logger.info(query_str)
    try:
        res = connection.search(query)
        total_results = len(res)
        logger.info(f"Found: {total_results} entries in the AUT catalogue")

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
                record_model = parse_raw_record(
                    raw_data,
                    "latin-1",
                    do_quality_assessment=False,
                    id_prefixes_to_ignore=None
                    if exclude_prefixes_serverside
                    else id_prefixes_to_exclude,
                    source=source,
                )
                if record_model:
                    results.append(record_model)

        logger.info(
            f"Returning page {page} with {len(results)} records (total: {total_results})"
        )
        return results, query_str, total_results
    except Exception as e:
        logger.error(f"Error searching AUT for person: {e}")
        return [], query_str, 0


def search_for_geographical_term_AUT(
    connection: zoom.Connection,
    geographical_term: str,
) -> tuple[list[ExistingMARCRecord], str]:
    page_num = 1
    _, query_str, total_results = search_for_geographical_term_AUT_paginated(
        connection, geographical_term, page=page_num, limit=0
    )

    fetched_records = []

    if total_results == 0:
        return fetched_records, query_str

    remaining_results, _, _ = search_for_geographical_term_AUT_paginated(
        connection,
        geographical_term,
        page=page_num,
        limit=total_results,
    )

    fetched_records.extend(remaining_results)

    return fetched_records, query_str


def search_for_geographical_term_AUT_paginated(
    connection: zoom.Connection,
    geographical_term: str,
    source: str = "AUT",
    page: int = 1,
    limit: int = 100,
) -> tuple[list[ExistingMARCRecord], str, int]:
    results = []
    query_str = _pqf_term(58, geographical_term, structure=1, truncation=1)

    query = zoom.Query("PQF", query_str)

    logger.info(query_str)
    try:
        res = connection.search(query)
        total_results = len(res)
        logger.info(f"Found: {total_results} entries in the AUT catalogue")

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
                record_model = parse_raw_record(
                    raw_data,
                    "latin-1",
                    do_quality_assessment=False,
                    id_prefixes_to_ignore=None,
                    source=source,
                )
                if record_model:
                    results.append(record_model)

        logger.info(
            f"Returning page {page} with {len(results)} records (total: {total_results})"
        )
        return results, query_str, total_results
    except Exception as e:
        logger.error(f"Error searching AUT for person: {e}")
        return [], query_str, 0


# if __name__ == "__main__":
#     from app.workflows.tasks.query_catalogues.z39_50_helpers import (
#         configure_utf8_connection,
#     )

#     conn = zoom.Connection("aleph.nkp.cz", 9991)
#     conn.databaseName = "AUT-UTF"
#     configure_utf8_connection(conn)

#     person_name = "Čapek Karel"
#     q_person = _pqf_term(1003, person_name, structure=1, truncation=1)
#     filtered_query = _build_query_excluding_id_prefixes(
#         q_person, AUTHORITY_ID_PREFIX_TO_SKIP
#     )

#     print("Base query:")
#     print(q_person)
#     base_res = conn.search(zoom.Query("PQF", q_person))
#     print(f"Base total: {len(base_res)}")

#     filtered_res = conn.search(filtered_query)
#     print(f"Filtered total: {len(filtered_res)}")
#     for res in filtered_res:
#         record: ExistingMARCRecord | None = parse_raw_record(
#             res.data,
#             "latin-1",
#             do_quality_assessment=False,
#             id_prefixes_to_ignore=None,
#             source="AUT",
#         )
#         if record:

#             print(record.record_id)

# from rich import print

# conn = zoom.Connection("aleph.nkp.cz", 9991)
# conn.databaseName = "AUT-UTF"

# # person_name = "Pozlovice"
# # query_str = _pqf_term(58, person_name, structure=1, truncation=1)

# # query = zoom.Query("PQF", query_str)

# # res = conn.search(query)


# # record = parse_raw_record(res[0].data, "latin-1")
# # print(record)

# records, query = search_for_geographical_term_AUT(conn, "Liberec")
# print(records)
# print(len(records))

# f151_filters = [
#     filter(lambda field: field.tag == "151", record.data_fields) for record in records
# ]

# f151 = [list(f151_filter) for f151_filter in f151_filters]

# f151_values = []
# for record in records:
#     filtered = list(filter(lambda field: field.tag == "151", record.data_fields))
#     if filtered and len(filtered) == 1:
#         f151_values.append(filtered[0])

# print(f151_values)
