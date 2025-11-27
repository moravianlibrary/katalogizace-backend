from PyZ3950 import zoom, asn1
import pymarc
from typing import Dict, Any, List, Optional, Union, Tuple
import logging
import codecs
from shared.models.catalogues.z3950 import AUTAttribute
from shared.models.catalogues.quality import (
    QualityScore,
)

import Levenshtein
from shared.models.marc.records import ExistingMarcRecord
from shared.workflows.helpers.name_converter import NameConverter
from shared.workflows.tasks.query_catalogues.validators import (
    rda_monograph_quality_dict,
)
from shared.workflows.tasks.query_catalogues.marc_dict_helpers import _pqf_term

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


def validate_isbn(SKC_connection: zoom.Connection, isbn: str) -> bool:
    """
    Validate ISBN by searching the NKC catalog.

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


def configure_utf8_connection(conn: zoom.Connection):
    """
    Configure a Z39.50 connection to use UTF-8 encoding for queries.

    This is necessary to support Czech diacritics and other non-ASCII characters.
    PyZ3950 defaults to ASCII encoding, which will fail on characters like 'ě', 'š', etc.
    """
    if hasattr(conn, "_cli") and conn._cli:
        encode_ctx = conn._cli.encode_ctx
        # Set UTF-8 codec
        utf8_codec = codecs.lookup("utf-8")

        # Set codec for common string types used in Z39.50 queries
        # IA5String (tag 0x16) - often used for query strings
        encode_ctx.set_codec(asn1.IA5String, utf8_codec)
        # GeneralString (tag 0x1B)
        encode_ctx.set_codec(asn1.GeneralString, utf8_codec)
        # UTF8String (tag 0x0C)
        encode_ctx.set_codec(asn1.UTF8String, utf8_codec)
        # VisibleString (tag 0x1A)
        encode_ctx.set_codec(asn1.VisibleString, utf8_codec)
        # OCTSTRING (tag 0x04) - octet strings
        encode_ctx.set_codec(asn1.OCTSTRING, utf8_codec)


year_pattern = r"\d{4}"


def convert_marc_dict_to_existing_record_model(
    record_dict: dict[str, Any],
    record_id: str,
    source: str,
    record_assessment_score: Optional[QualityScore] = None,
) -> ExistingMarcRecord:
    rec = {}
    rec["leader"] = record_dict.get("leader", "")
    rec["record_id"] = record_id
    special_fields, normal_fields = [], []
    for field_dict in record_dict.get("fields", []):
        for tag, val in field_dict.items():
            if isinstance(val, str):
                special_fields.append({"tag": tag, "value": val})
            elif isinstance(val, dict):
                marc_subfields = [
                    {"code": k, "value": v}
                    for sf in val.get("subfields", [])
                    for k, v in sf.items()
                ]
                normal_fields.append(
                    {
                        "tag": tag,
                        "ind1": val.get("ind1", ""),
                        "ind2": val.get("ind2", ""),
                        "subfields": marc_subfields,
                    }
                )
    rec["special_fields"] = special_fields
    rec["normal_fields"] = normal_fields
    rec["record_id"] = record_id
    rec["source"] = source
    if record_assessment_score:
        rec["quality_assessment"] = record_assessment_score
    existing_record = ExistingMarcRecord.model_validate(rec)
    return existing_record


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


def search_for_existing_records(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    isbn: Optional[str] = None,
) -> list[ExistingMarcRecord]:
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
                existing_marc_record = convert_marc_dict_to_existing_record_model(
                    record_dict,
                    quality_assessment.record_id,
                    source="SKC",
                    record_assessment_score=quality_assessment.score,
                )
                records.append(existing_marc_record)
        if records:
            logger.info(
                f"Found {len(records)} existing records by ISBN {isbn}, skipping further search."
            )
            return records

    query_parts = []
    if title:
        clean_title = (
            title.replace(".", " ")
            .replace(",", " ")
            .replace(":", " ")
            .replace(";", " ")
        )

        title_words = [w for w in clean_title.split() if len(w) > 2]
        if title_words:
            q_title = _pqf_term(4, title_words[0], structure=2, truncation=1)

            for word in title_words[1:]:
                term = _pqf_term(4, word, structure=2, truncation=1)
                q_title = f"@and {q_title} {term}"

            query_parts.append(q_title)
        else:
            # Fallback for very short titles (e.g. "To") where filtering removed everything.
            q_title = _pqf_term(4, title, structure=1)
            query_parts.append(q_title)
    if authors and any(authors):
        raw_author_str = " ".join(authors)
        clean_author_str = raw_author_str.replace(".", " ").replace(",", " ")
        clean_author_parts = [
            word for word in clean_author_str.split() if len(word) > 1
        ]
        clean_author_str = " ".join(clean_author_parts)

        q_author = _pqf_term(1003, clean_author_str, structure=6, truncation=1)
        query_parts.append(q_author)

    if year:
        q_year = _pqf_term(31, str(year), structure=None)
        query_parts.append(q_year)

    if len(query_parts) == 3:
        query_str = f"@and @and {query_parts[0]} {query_parts[1]} {query_parts[2]}"
    elif len(query_parts) == 2:
        query_str = f"@and {query_parts[0]} {query_parts[1]}"
    elif len(query_parts) == 1:
        query_str = query_parts[0]
    else:
        logger.warning("No search criteria available")
        # connection.close()
        return []

    query = zoom.Query("PQF", query_str)
    logger.info("PQF query (SKC): %s", query_str)

    res = connection.search(query)

    logger.info(f"Found {len(res)} entries in the SKC catalogue")

    existing_records = []
    if len(res) > 0:
        for i in range(len(res)):
            record = res[i]
            raw_data = record.data
            raw_data = raw_data.encode("latin-1")
            record = pymarc.Record(data=raw_data)  # type: ignore
            record_dict = record.as_dict()
            quality_assessment = rda_monograph_quality_dict(record_dict)
            if not quality_assessment:
                continue
            if record_dict is not None and quality_assessment is not None:
                existing_marc_record = convert_marc_dict_to_existing_record_model(
                    record_dict,
                    quality_assessment.record_id,
                    source="SKC",
                    record_assessment_score=quality_assessment.score,
                )
                existing_records.append(existing_marc_record)

    return existing_records


def _strip_honorifics(name: str) -> str:
    parts = [
        p
        for p in name.replace(",", " ").split()
        if p.lower().strip(".") not in _HONORIFICS
    ]
    return " ".join(parts).strip()


def filter_people_records_100_a(
    records: list[ExistingMarcRecord],
    query: str,
    min_levenshtein_sim: float = 0.75,
    use_inverted_name: bool = True,
) -> list[ExistingMarcRecord]:
    passing_records = []
    for record in records:
        if min_levenshtein_sim <= 0.0:
            passing_records.append(record)
            continue
        for field in record.normal_fields:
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
    connection: zoom.Connection, record_id: str
) -> Optional[ExistingMarcRecord]:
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
            raw_data = raw_data.encode("latin-1")
            marc_record = pymarc.Record(data=raw_data)  # type: ignore
            record_dict = marc_record.as_dict()
            record_id = record_dict.get("001", {}).get("data", "")
            record_model = convert_marc_dict_to_existing_record_model(
                record_dict, record_id, source="AUT"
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
) -> Tuple[List[ExistingMarcRecord], str, int]:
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
                marc_record = pymarc.Record(data=raw_data)  # type: ignore
                record_dict = marc_record.as_dict()
                record_id = record_dict.get("001", {}).get("data", "")
                record_model = convert_marc_dict_to_existing_record_model(
                    record_dict, record_id, source="AUT"
                )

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
    connection: zoom.Connection, person_name: str, or_surname: bool = False
) -> Tuple[list[ExistingMarcRecord], str]:
    page_num = 1
    _, query_str, total_results = search_for_person_AUT_paginated(
        connection, person_name, or_surname, page=page_num, limit=0
    )

    fetched_records = []

    if total_results == 0:
        return fetched_records, query_str

    remaining_results, _, _ = search_for_person_AUT_paginated(
        connection, person_name, or_surname, page=page_num, limit=total_results
    )

    fetched_records.extend(remaining_results)

    return fetched_records, query_str


def search_for_person_AUT_paginated(
    connection: zoom.Connection,
    person_name: str,
    or_surname: bool = False,
    page: int = 1,
    limit: int = 100,
    id_prefixes_to_exclude: List[str] = AUTHORITY_ID_PREFIX_TO_SKIP,
) -> Tuple[List[ExistingMarcRecord], str, int]:
    results = []
    query_str = None

    q_person_whole_name = _strip_honorifics(person_name)
    q_person_surname = person_name.split(" ")[-1]
    if or_surname:
        query_str = f'@or @attr 1=1003 "{q_person_whole_name}" @attr 1=1003 "{q_person_surname}"'
    else:
        query_str = f'@attr 1=1003 "{q_person_whole_name}"'
    query = zoom.Query(
        "PQF",
        query_str,
    )

    logger.info(query_str)
    try:
        res = connection.search(query)
        logger.info(f"Found: {len(res)} entries in the AUT catalogue")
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
                raw_data = raw_data.encode("latin-1")

                record = pymarc.Record(data=raw_data)  # type: ignore
                record_dict = record.as_dict()
                record_id = record_dict.get("fields", {})[0].get("001", "")

                # Skip records with excluded prefixes
                if any(
                    record_id.startswith(prefix) for prefix in id_prefixes_to_exclude
                ):
                    logger.debug(
                        f"Skipping AUT record ID {record_id} due to excluded prefix"
                    )
                    continue

                record_model = convert_marc_dict_to_existing_record_model(
                    record_dict, record_id, source="AUT"
                )
                results.append(record_model)
        logger.info(
            f"Returning page {page} with {len(results)} records (total: {total_results})"
        )
        return results, query_str, total_results
    except Exception as e:
        logger.error(f"Error searching AUT for person: {e}")
        return [], query_str, 0


# conn = zoom.Connection("aleph.nkp.cz", 9991)
# conn.databaseName = "AUT"
# configure_utf8_connection(conn)

# res, q = search_for_person_AUT(conn, "Ladislav Kunte")


# skc_conn = zoom.Connection("aleph.nkp.cz", 9991)
# skc_conn.databaseName = "SKC-UTF"
# configure_utf8_connection(skc_conn)

# existing_records = search_for_existing_records(
#     skc_conn, title="", authors=["Božena Němcová"]
# )
