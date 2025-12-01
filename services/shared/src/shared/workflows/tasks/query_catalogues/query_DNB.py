from typing import Dict, Any, Optional, Union
import logging
import unicodedata
from shared.models.marc.records import ExistingMarcRecord
import requests
import xml.etree.ElementTree as ET
from shared.workflows.tasks.query_catalogues.format_convertors import (
    convert_marcxml_to_existing_record_model,
)


logger = logging.getLogger(__name__)


def remove_diacritics(input_str: str) -> str:
    normalized_str = unicodedata.normalize("NFD", input_str)
    return "".join(
        char for char in normalized_str if unicodedata.category(char) != "Mn"
    )


FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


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
    source: str = "Deutsche Nationalbibliothek (SRU)",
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
        response = requests.get(base_url, params=params)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error connecting to {source}: {e}")
        return []
    root = ET.fromstring(response.content)
    ns = {
        "sru": "http://www.loc.gov/zing/srw/",
        "marc": "http://www.loc.gov/MARC21/slim",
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
    source: str = "Deutsche Nationalbibliothek (SRU)",
    maximum_records: int = 20,
) -> list[ExistingMarcRecord]:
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
        response = requests.get(base_url, params=params)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error connecting to {source}: {e}")
        return []

    root = ET.fromstring(response.content)

    ns = {
        "sru": "http://www.loc.gov/zing/srw/",
        "marc": "http://www.loc.gov/MARC21/slim",
    }

    records = root.findall(".//marc:record", ns)

    logger.info(f"Found {len(records)} entries in the {source} catalogue")

    if records:
        for record in records:
            existing_record = convert_marcxml_to_existing_record_model(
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
    source: str = "Deutsche Nationalbibliothek (SRU)",
    page: int = 1,
    limit: int = 10,
) -> tuple[list[ExistingMarcRecord], str, int]:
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
        response = requests.get(base_url, params=params)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error connecting to {source}: {e}")
        return [], query_str, 0

    root = ET.fromstring(response.content)
    ns = {
        "sru": "http://www.loc.gov/zing/srw/",
        "marc": "http://www.loc.gov/MARC21/slim",
    }

    num_records_elem = root.find(".//sru:numberOfRecords", ns)
    total_records = (
        int(num_records_elem.text)
        if num_records_elem is not None and num_records_elem.text is not None
        else 0
    )

    logger.info(f"Found {total_records} total entries in the {source} catalogue")

    records = root.findall(".//marc:record", ns)
    existing_records = []

    if records:
        for record in records:
            existing_record = convert_marcxml_to_existing_record_model(
                record, source=source, namespaces=ns
            )
            if existing_record:
                existing_records.append(existing_record)

    return existing_records, query_str, total_records
