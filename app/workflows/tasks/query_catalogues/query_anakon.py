from typing import Any

import requests
from requests import HTTPError

from app.schemas.catalogues.anakon import (
    AutoCompleteContext,
    AutoCompleteSpecificContext,
    Autocomplete650Suggestion,
    AutocompleteResponse,
    AutocompleteSuggestion,
)
from app.schemas.MARC.fields import MARCSubfield
from app.schemas.MARC.records import (
    ExistingMARCRecord,
    ExistingMARCRecordControlField,
    ExistingMARCRecordDataField,
)
from app.workflows.tasks.query_catalogues.query_AUT import AUTHORITY_ID_PREFIX_TO_SKIP
import logging
from app.core.settings import get_workflow_settings

logger = logging.getLogger(__name__)
workflow_settings = get_workflow_settings()

SOURCE = "Anakon"
URL = "https://anakon.test.api.trinera.cloud/api/v3/search"


def get_auth_header() -> dict[str, str]:
    return {"Authorization": f"Basic {workflow_settings.anakon_access_key}"}


class AnakonRequestError(Exception):
    def __init__(
        self,
        status_code: int,
        detail: str = "Anakon request failed",
        response_body: str | None = None,
    ):
        self.status_code = status_code
        self.detail = detail
        self.response_body = response_body
        super().__init__(detail)


def build_AUT_search_payload(
    query: str,
    size: int,
    take_from: int,
    base: str = "AUT",
    library: str = "opendata",
) -> dict[str, Any]:
    return {
        "size": size,
        "track_total_hits": True,
        "from": take_from,
        "query": {
            "bool": {
                "must": [
                    {"term": {"library.keyword": library}},
                    {"term": {"base.keyword": base}},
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
                                                                "value": f"*{query}*",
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
                                                                "value": f"*{query}*",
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


def build_autocomplete_payload(
    context: AutoCompleteContext, library: str = "opendata"
) -> dict[str, Any]:
    field = (
        f"cf_{context.field}"
        if context.field in ["001", "003", "005", "006", "007", "008"]
        else f"df_{context.field}"
    )
    return {
        "size": 0,
        "query": {
            "bool": {
                "filter": [
                    {"term": {"library.keyword": library}},
                    {"terms": {"base.keyword": context.bases}},
                    {
                        "nested": {
                            "path": f"{field}",
                            "query": {
                                "wildcard": {
                                    f"{field}.{context.subfield}.keyword": {
                                        "value": f"{context.query}*",
                                        "case_insensitive": True,
                                    }
                                }
                            },
                        }
                    },
                ]
            }
        },
        "aggs": {
            "sample": {
                "sampler": {"shard_size": 5000},
                "aggs": {
                    "query_aggregation": {
                        "nested": {"path": f"{field}"},
                        "aggs": {
                            "only_matching": {
                                "filter": {
                                    "wildcard": {
                                        f"{field}.{context.subfield}.keyword": {
                                            "value": f"{context.query}*",
                                            "case_insensitive": True,
                                        }
                                    }
                                },
                                "aggs": {
                                    "values": {
                                        "terms": {
                                            "field": f"{field}.{context.subfield}.keyword",
                                            "size": context.limit,
                                            "shard_size": 500,
                                            "order": {"_count": "desc"},
                                        }
                                    }
                                },
                            }
                        },
                    }
                },
            }
        },
    }


def build_650_autocomplete_payload(
    context: AutoCompleteSpecificContext,
) -> dict[str, Any]:
    payload = {
        "size": 0,
        "track_total_hits": True,
        "from": 0,
        "query": {
            "bool": {
                "must": [
                    {"term": {"library.keyword": "mzk"}},
                    {"term": {"base.keyword": "MZK01"}},
                    {
                        "nested": {
                            "path": "df_650",
                            "query": {
                                "bool": {
                                    "must": [
                                        {
                                            "wildcard": {
                                                "df_650.a.keyword": {
                                                    "value": f"{context.query}*",
                                                    "case_insensitive": True,
                                                }
                                            }
                                        }
                                    ]
                                }
                            },
                        }
                    },
                ]
            }
        },
        "aggs": {
            "df_650_nested": {
                "nested": {"path": "df_650"},
                "aggs": {
                    "only_matching": {
                        "filter": {
                            "wildcard": {
                                "df_650.a.keyword": {
                                    "value": f"{context.query}*",
                                    "case_insensitive": True,
                                }
                            }
                        },
                        "aggs": {
                            "df_650.a": {
                                "terms": {
                                    "field": "df_650.a.keyword",
                                    "size": context.limit * 10,
                                },  # I'm taking more than the limit so that I can be sure that enough results survive the filtering
                                "aggs": {
                                    "df_650.7": {
                                        "terms": {
                                            "field": "df_650.7.keyword",
                                            "size": context.limit * 10,
                                        },
                                        "aggs": {"to_root": {"reverse_nested": {}}},
                                    }
                                },
                            }
                        },
                    }
                },
            }
        },
    }
    return payload


def fetch_post_response(payload) -> dict[str, Any]:
    response = requests.post(
        URL,
        headers=get_auth_header(),
        json=payload,
        timeout=30,
    )
    if not response.ok:
        logger.error(
            "Anakon request failed: status=%s body=%s payload=%s",
            response.status_code,
            response.text,
            payload,
        )
    try:
        response.raise_for_status()
    except HTTPError as e:
        raise AnakonRequestError(
            status_code=response.status_code,
            detail=f"Anakon request failed with status {response.status_code}",
            response_body=response.text,
        ) from e
    return response.json()


def anakon_search_650_autocomplete(
    context: AutoCompleteSpecificContext,
) -> list[Autocomplete650Suggestion]:

    payload = build_650_autocomplete_payload(context)
    response_dict = fetch_post_response(payload)
    buckets = (
        response_dict.get("aggregations", {})
        .get("df_650_nested", {})
        .get("only_matching", {})
        .get("df_650.a", {})
        .get("buckets", [])
    )
    results: list[Autocomplete650Suggestion] = []
    for bucket in buckets:
        df_650_a_key = bucket.get("key")
        df_650_7_keys = [
            sub_bucket.get("key")
            for sub_bucket in bucket.get("df_650.7", {}).get("buckets", [])
        ]
        df_650_7_key = None
        if df_650_7_keys:
            df_650_7_key = df_650_7_keys[0]
        if context.dictionary == "czenas" and df_650_7_key is not None:
            results.append(Autocomplete650Suggestion(a=df_650_a_key, id_7=df_650_7_key))
        elif context.dictionary == "eczenas" and df_650_7_key is None:
            results.append(Autocomplete650Suggestion(a=df_650_a_key, id_7=None))
        if len(results) == context.limit:
            break
    return results


def anakon_search_autocomplete(context: AutoCompleteContext) -> AutocompleteResponse:
    payload = build_autocomplete_payload(context)
    response_dict = fetch_post_response(payload)
    suggestions = process_autocompletion_response(response_dict)
    return AutocompleteResponse(
        query=context.query,
        field=context.field,
        subfield=context.subfield,
        suggestions=suggestions,
    )


def process_autocompletion_response(
    response_dict: dict[str, Any],
) -> list[AutocompleteSuggestion]:
    total_doc_hits = response_dict.get("hits", {}).get("total", {}).get("value", None)
    if not total_doc_hits:
        return []

    buckets = (
        response_dict.get("aggregations", {})
        .get("sample", {})
        .get("query_aggregation", {})
        .get("only_matching", {})
        .get("values", {})
        .get("buckets", [])
    )
    if not buckets:
        return []

    hits = []
    for hit in buckets:
        hits.append(
            AutocompleteSuggestion(
                value=hit.get("key", ""), count=hit.get("doc_count", 0)
            )
        )
    return hits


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
    payload_initial = build_AUT_search_payload(person_name, size=0, take_from=0)
    response_dict_initial = fetch_post_response(payload_initial)
    total_records = (
        response_dict_initial.get("hits", {}).get("total", {}).get("value", {})
    )
    if not total_records:
        return [], query

    payload = build_AUT_search_payload(person_name, size=total_records, take_from=0)
    response_dict = fetch_post_response(payload)
    records = parse_hits(response_dict)
    records = filter_records_by_id_prefixes(records, AUTHORITY_ID_PREFIX_TO_SKIP)
    logger.info(f"ANAKON found {len(records)} records | query: {query}")
    return records, query


def search_for_person_AUT_anakon_paginated(
    person_name: str, page: int = 1, limit: int = 100
) -> tuple[list[ExistingMARCRecord], str, int]:
    query = preprocess_name(person_name)
    start_idx = (page - 1) * limit

    payload = build_AUT_search_payload(person_name, size=limit, take_from=start_idx)

    response_dict = fetch_post_response(payload)
    total_records = response_dict.get("hits", {}).get("total", {}).get("value", {})
    print(f"QUERY: {query}, TOTAL: {total_records}")
    if not total_records:
        return [], query, 0

    records = parse_hits(response_dict)
    return records, query, total_records


def build_marc_record(
    source_payload: dict[str, Any], base: str = "AUT", source: str = "Anakon"
) -> ExistingMARCRecord:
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
        source=f"{base} ({source})",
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
