from typing import Dict, Any, Optional, Union
import logging
import unicodedata
from app.schemas.MARC.records import ExistingMARCRecord
import requests
from lxml import etree as LET
from app.workflows.books.tasks.query_catalogues.format_convertors import (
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


def build_query_str_DNB(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
) -> str:
    query_parts = []
    if title:
        title_parts = title.split()
        query_parts_title = [f'dc.title="{part}*"' for part in title_parts]
        query_parts.extend(query_parts_title)

    if authors:
        for author in authors:
            author_parts = author.split()
            for part in author_parts:
                clean_part = part.replace(",", "")
                if clean_part:
                    query_parts.append(f'dc.creator="{clean_part}*"')

    if year:
        query_parts.append(f'dc.date="{year}"')

    if not query_parts:
        logger.warning("No search criteria available")
        return ""

    query_str = " AND ".join(query_parts)
    return query_str


def search_for_existing_records_all_DNB(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    source: str = "DNB",
    base_url: str = "https://services.dnb.de/sru/dnb",
):
    query_str = build_query_str_DNB(title, authors, year)

    params = {
        "operation": "searchRetrieve",
        "version": "1.1",
        "query": query_str,
        "recordSchema": "MARC21-xml",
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
    return search_for_existing_records_DNB(
        query_str, base_url=base_url, source=source, maximum_records=total_records
    )


def search_for_existing_records_DNB(
    query_str: str,
    base_url: str = "https://services.dnb.de/sru/dnb",
    source: str = "DNB",
    maximum_records: int = 20,
) -> list[ExistingMARCRecord]:
    existing_records = []

    params = {
        "operation": "searchRetrieve",
        "version": "1.1",
        "query": query_str,
        "recordSchema": "MARC21-xml",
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


def search_for_existing_records_DNB_paginated(
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    base_url: str = "https://services.dnb.de/sru/dnb",
    source: str = "DNB",
    page: int = 1,
    limit: int = 10,
) -> tuple[list[ExistingMARCRecord], str, int]:
    query_str = build_query_str_DNB(title, authors, year)
    if not query_str:
        return [], "", 0

    start_record = (page - 1) * limit + 1

    params = {
        "operation": "searchRetrieve",
        "version": "1.1",
        "query": query_str,
        "recordSchema": "MARC21-xml",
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
