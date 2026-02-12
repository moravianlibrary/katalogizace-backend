from typing import Any

import requests


from app.schemas.MARC.fields import MARCSubfield
from app.schemas.MARC.records import (
    ExistingMARCRecord,
    ExistingMARCRecordControlField,
    ExistingMARCRecordDataField,
)
from app.workflows.tasks.query_catalogues.query_AUT import AUTHORITY_ID_PREFIX_TO_SKIP
import os
import logging

logger = logging.getLogger(__name__)

BASE = "AUT"
SOURCE = "Anakon"
LIBRARY = "opendata"
URL = "https://anakon.test.api.trinera.cloud/api/v3/search"
AUTH_HEADER = {"Authorization": f"Basic {os.getenv('ANAKON_ACCESS_KEY')}"}


def build_payload(search_term: str, size: int, take_from: int) -> dict[str, Any]:
    return {
        "size": size,
        "track_total_hits": True,
        "from": take_from,
        "query": {
            "bool": {
                "must": [
                    {"term": {"library.keyword": LIBRARY}},
                    {"term": {"base.keyword": BASE}},
                    {
                        "bool": {
                            "should": [
                                {
                                    "nested": {
                                        "path": "df_100",
                                        "query": {
                                            "bool": {
                                                "must": [
                                                    {
                                                        "wildcard": {
                                                            "df_100.a.keyword": {
                                                                "value": f"*{search_term}*",
                                                                "case_insensitive": True,
                                                            }
                                                        }
                                                    }
                                                ]
                                            }
                                        },
                                    }
                                },
                                {
                                    "nested": {
                                        "path": "df_700",
                                        "query": {
                                            "bool": {
                                                "must": [
                                                    {
                                                        "wildcard": {
                                                            "df_700.a.keyword": {
                                                                "value": f"*{search_term}*",
                                                                "case_insensitive": True,
                                                            }
                                                        }
                                                    }
                                                ]
                                            }
                                        },
                                    }
                                },
                            ],
                            "minimum_should_match": 1,
                        }
                    },
                ]
            }
        },
    }


def fetch_response(
    search_term: str, size: int = 100, take_from: int = 0
) -> dict[str, Any]:
    response = requests.post(
        URL,
        headers=AUTH_HEADER,
        json=build_payload(search_term, size, take_from),
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def preprocess_name(name: str) -> str:
    processed_name = name.strip().replace(".", "")
    processed_name = " ".join(
        [part for part in processed_name.split(" ") if len(part) > 1]
    )
    return processed_name


def filter_record_by_id_prefixes(
    record: ExistingMARCRecord, id_prefixes_to_ignore: list[str]
) -> bool:
    # True -> should be excluded, False -> should be kept
    for prefix in id_prefixes_to_ignore:
        if record.record_id.startswith(prefix):
            return True

    return False


def filter_records_by_id_prefixes(
    records: list[ExistingMARCRecord], id_prefixes_to_ignore: list[str]
):
    result = []
    for record in records:
        if not filter_record_by_id_prefixes(record, id_prefixes_to_ignore):
            result.append(record)
    return result


def search_for_person_AUT_anakon(
    person_name: str,
) -> tuple[list[ExistingMARCRecord], str]:
    query = preprocess_name(person_name)
    response_dict_initial = fetch_response(person_name, size=0)
    total_records = (
        response_dict_initial.get("hits", {}).get("total", {}).get("value", {})
    )
    if not total_records:
        return [], query

    response_dict = fetch_response(query, total_records)
    records = parse_hits(response_dict)
    records = filter_records_by_id_prefixes(records, AUTHORITY_ID_PREFIX_TO_SKIP)
    logger.info(f"ANAKON found {len(records)} records | query: {query}")
    return records, query


def search_for_person_AUT_anakon_paginated(
    person_name: str, page: int = 1, limit: int = 100
) -> tuple[list[ExistingMARCRecord], str, int]:
    query = preprocess_name(person_name)
    start_idx = (page - 1) * limit

    response_dict = fetch_response(person_name, size=limit, take_from=start_idx)
    total_records = response_dict.get("hits", {}).get("total", {}).get("value", {})
    print(f"QUERY: {query}, TOTAL: {total_records}")
    if not total_records:
        return [], query, 0

    records = parse_hits(response_dict)
    return records, query, total_records


def build_marc_record(source_payload: dict[str, Any]) -> ExistingMARCRecord:
    control_fields_source = {
        field_name.replace("cf_", ""): val
        for field_name, val in source_payload.items()
        if field_name.startswith("cf")
    }
    data_fields_source = {
        field_name.replace("df_", ""): val
        for field_name, val in source_payload.items()
        if field_name.startswith("df")
    }

    control_fields = [
        ExistingMARCRecordControlField(tag=tag, value=value)
        for tag, value in control_fields_source.items()
    ]

    data_fields: list[ExistingMARCRecordDataField] = []
    for tag, subfields_dicts in data_fields_source.items():
        for subfield_dict in subfields_dicts:
            subfields: list[MARCSubfield] = []
            ind1 = ""
            ind2 = ""
            for subfield_code, value in subfield_dict.items():
                if subfield_code == "ind_1":
                    ind1 = value.replace("_", "")
                    continue
                if subfield_code == "ind_2":
                    ind2 = value.replace("_", "")
                    continue
                subfields.append(MARCSubfield(code=subfield_code, value=value))
            data_fields.append(
                ExistingMARCRecordDataField(
                    tag=tag, ind1=ind1, ind2=ind2, subfields=subfields
                )
            )
    record_id = "".join(source_payload.get("id", "").split(":")[-1])

    return ExistingMARCRecord(
        record_id=record_id,
        leader=source_payload.get("leader", ""),
        source=f"{BASE} ({SOURCE})",
        data_fields=data_fields,
        control_fields=control_fields,
    )


def parse_hits(response_dict: dict[str, Any]) -> list[ExistingMARCRecord]:
    hits = response_dict.get("hits", {}).get("hits", [])
    records: list[ExistingMARCRecord] = []
    for hit in hits:
        source_payload = hit.get("_source", {})
        records.append(build_marc_record(source_payload))
    return records
