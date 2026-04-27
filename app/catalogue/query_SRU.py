from typing import Dict, Any, Optional, Union
import logging
import unicodedata
from app.schemas.MARC.records import ExistingMARCRecord
import requests
from lxml import etree as LET
from app.catalogue.format_convertors import (
    convert_MARCxml_to_existing_record_model,
)


logger = logging.getLogger(__name__)

DNB_HTTP_TIMEOUT_SECONDS = 10.0


def remove_diacritics(input_str: str) -> str:
    normalized_str = unicodedata.normalize("NFD", input_str)
    return "".join(
        char for char in normalized_str if unicodedata.category(char) != "Mn"
    )


FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


def _parse_remote_xml(xml_content: bytes, source: str) -> Optional[LET._Element]:
    try:
        parser = LET.XMLParser(
            resolve_entities=False,
            no_network=True,
            load_dtd=False,
            dtd_validation=False,
            huge_tree=False,
            recover=False,
        )
        return LET.fromstring(xml_content, parser=parser)
    except LET.XMLSyntaxError as e:
        logger.error("Invalid or unsafe XML response from %s: %s", source, e)
        return None


def build_query_str_SRU(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    title_index: str = "dc.title",
    creator_index: str = "dc.creator",
    date_index: str = "dc.date",
) -> str:
    query_parts = []
    if title:
        title_parts = title.split()
        query_parts_title = [f'{title_index}="{part}*"' for part in title_parts]
        query_parts.extend(query_parts_title)

    if authors:
        for author in authors:
            author_parts = author.split()
            for part in author_parts:
                clean_part = part.replace(",", "")
                if clean_part:
                    query_parts.append(f'{creator_index}="{clean_part}*"')

    if year:
        query_parts.append(f'{date_index}="{year}"')

    if not query_parts:
        logger.warning("No search criteria available")
        return ""

    query_str = " AND ".join(query_parts)
    return query_str


def _log_sru_diagnostics(root: LET._Element, source: str) -> None:
    ns = {"diag": "http://www.loc.gov/zing/srw/diagnostic/"}
    diagnostics = root.findall(".//diag:diagnostic", ns)
    for diagnostic in diagnostics:
        uri = diagnostic.findtext("diag:uri", namespaces=ns)
        message = diagnostic.findtext("diag:message", namespaces=ns)
        details = diagnostic.findtext("diag:details", namespaces=ns)
        diagnostic_parts = [part for part in (uri, message, details) if part]
        logger.warning("SRU diagnostic from %s: %s", source, " - ".join(diagnostic_parts))


def search_for_existing_records_all_SRU(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "DNB",
    base_url: str = "https://services.dnb.de/sru/dnb",
    version: str = "1.1",
    record_schema: str = "MARC21-xml",
    title_index: str = "dc.title",
    creator_index: str = "dc.creator",
    date_index: str = "dc.date",
    records_limit: Optional[int] = None,
) -> list[ExistingMARCRecord]:
    query_str = build_query_str_SRU(
        title,
        authors,
        year,
        title_index=title_index,
        creator_index=creator_index,
        date_index=date_index,
    )

    params = {
        "operation": "searchRetrieve",
        "version": version,
        "query": query_str,
        "recordSchema": record_schema,
        "maximumRecords": 1,
    }
    try:
        response = requests.get(
            base_url,
            params=params,
            timeout=DNB_HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error connecting to {source}: {e}")
        return []
    root = _parse_remote_xml(response.content, source)
    if root is None:
        return []
    _log_sru_diagnostics(root, source)
    ns = {
        "sru": "http://www.loc.gov/zing/srw/",
        "MARC": "http://www.loc.gov/MARC21/slim",
    }
    num_records_elem = root.find(".//sru:numberOfRecords", ns)
    if num_records_elem is None or num_records_elem.text is None:
        logger.info(f"No records found in {source}")
        return []
    total_records = int(num_records_elem.text) if num_records_elem is not None else 0
    logger.info(f"Total records found in {source}: {total_records}")
    if total_records == 0:
        return []
    maximum_records = total_records
    if records_limit is not None:
        maximum_records = min(total_records, records_limit)
    return search_for_existing_records_SRU(
        query_str,
        base_url=base_url,
        source=source,
        maximum_records=maximum_records,
        version=version,
        record_schema=record_schema,
    )


def search_for_existing_records_SRU(
    query_str: str,
    base_url: str = "https://services.dnb.de/sru/dnb",
    source: str = "DNB",
    maximum_records: int = 20,
    version: str = "1.1",
    record_schema: str = "MARC21-xml",
) -> list[ExistingMARCRecord]:
    existing_records = []

    params = {
        "operation": "searchRetrieve",
        "version": version,
        "query": query_str,
        "recordSchema": record_schema,
        "maximumRecords": maximum_records,
    }

    logger.info(f"SRU query ({source}): %s", query_str)

    try:
        response = requests.get(
            base_url,
            params=params,
            timeout=DNB_HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error connecting to {source}: {e}")
        return []

    root = _parse_remote_xml(response.content, source)
    if root is None:
        return []
    _log_sru_diagnostics(root, source)

    ns = {
        "sru": "http://www.loc.gov/zing/srw/",
        "MARC": "http://www.loc.gov/MARC21/slim",
    }

    records = root.findall(".//MARC:record", ns)

    logger.info(f"Found {len(records)} entries in the {source} catalogue")

    if records:
        for record in records:
            existing_record = convert_MARCxml_to_existing_record_model(
                record, source=source, namespaces=ns
            )
            if existing_record:
                existing_records.append(existing_record)

    return existing_records


def search_for_existing_records_SRU_paginated(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    base_url: str = "https://services.dnb.de/sru/dnb",
    source: str = "DNB",
    page: int = 1,
    limit: int = 10,
    version: str = "1.1",
    record_schema: str = "MARC21-xml",
    title_index: str = "dc.title",
    creator_index: str = "dc.creator",
    date_index: str = "dc.date",
) -> tuple[list[ExistingMARCRecord], str, int]:
    query_str = build_query_str_SRU(
        title,
        authors,
        year,
        title_index=title_index,
        creator_index=creator_index,
        date_index=date_index,
    )
    if not query_str:
        return [], "", 0

    start_record = (page - 1) * limit + 1

    params = {
        "operation": "searchRetrieve",
        "version": version,
        "query": query_str,
        "recordSchema": record_schema,
        "maximumRecords": limit,
        "startRecord": start_record,
    }

    logger.info(f"SRU query ({source}): %s (page {page}, limit {limit})", query_str)

    try:
        response = requests.get(
            base_url,
            params=params,
            timeout=DNB_HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error connecting to {source}: {e}")
        return [], query_str, 0

    root = _parse_remote_xml(response.content, source)
    if root is None:
        return [], query_str, 0
    _log_sru_diagnostics(root, source)
    ns = {
        "sru": "http://www.loc.gov/zing/srw/",
        "MARC": "http://www.loc.gov/MARC21/slim",
    }

    num_records_elem = root.find(".//sru:numberOfRecords", ns)
    total_records = (
        int(num_records_elem.text)
        if num_records_elem is not None and num_records_elem.text is not None
        else 0
    )

    logger.info(f"Found {total_records} total entries in the {source} catalogue")

    records = root.findall(".//MARC:record", ns)
    existing_records = []

    if records:
        for record in records:
            existing_record = convert_MARCxml_to_existing_record_model(
                record, source=source, namespaces=ns
            )
            if existing_record:
                existing_records.append(existing_record)

    return existing_records, query_str, total_records
