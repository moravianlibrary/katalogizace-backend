from typing import Any

import requests
from requests import HTTPError
from requests.auth import HTTPBasicAuth

from app.schemas.catalogues.anakon import (
    AutocompleteContext,
    AutocompletePersonContext,
    AutocompletePersonSuggestion,
    AutocompleteDictionaryContext,
    AutocompleteDictionarySuggestion,
    AutocompleteResponse,
    AutocompleteSuggestion,
)
from app.schemas.MARC.fields import MARCSubfield
from app.schemas.MARC.records import (
    ExistingMARCRecord,
    ExistingMARCRecordControlField,
    ExistingMARCRecordDataField,
)
from app.workflows.helpers.name_converter import NameConverter
from app.workflows.books.tasks.query_catalogues.query_AUT import (
    AUTHORITY_ID_PREFIX_TO_SKIP,
)
import logging
from app.core.settings import get_workflow_settings

logger = logging.getLogger(__name__)
workflow_settings = get_workflow_settings()

SOURCE = "Anakon"


def get_auth() -> HTTPBasicAuth:
    username = workflow_settings.anakon_elastic_username
    password = workflow_settings.anakon_elastic_password
    if not username or not password:
        raise ValueError(
            "Missing Anakon credentials. Set ANAKON_ELASTIC_USERNAME and "
            "ANAKON_ELASTIC_PASSWORD."
        )
    return HTTPBasicAuth(username, password)


def get_anakon_elastic_url() -> str:
    url = workflow_settings.anakon_elastic_url
    if not url:
        raise ValueError("Missing Anakon URL. Set ANAKON_ELASTIC_URL.")
    return url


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
    id_prefixes_to_exclude: list[str] | None = AUTHORITY_ID_PREFIX_TO_SKIP,
) -> dict[str, Any]:
    clean_prefixes = [p.strip() for p in (id_prefixes_to_exclude or []) if p.strip()]

    def build_field_should_clause(path: str, name_value: str) -> dict[str, Any]:
        field_a = f"{path}.a.keyword"
        field_7 = f"{path}.7.keyword"

        must_clauses_for_field: list[dict[str, Any]] = [
            {
                "nested": {
                    "path": path,
                    "query": {
                        "bool": {
                            "must": [
                                {
                                    "wildcard": {
                                        field_a: {
                                            "value": name_value,
                                            "case_insensitive": True,
                                        }
                                    }
                                }
                            ]
                        }
                    },
                }
            }
        ]

        if clean_prefixes:
            must_not_prefixes = [
                {
                    "wildcard": {
                        field_7: {
                            "value": f"{prefix}*",
                            "case_insensitive": True,
                        }
                    }
                }
                for prefix in clean_prefixes
            ]
            must_clauses_for_field.append(
                {
                    "nested": {
                        "path": path,
                        "query": {
                            "bool": {
                                "must": [{"bool": {"must_not": must_not_prefixes}}]
                            }
                        },
                    }
                }
            )

        return {"bool": {"must": must_clauses_for_field}}

    must_clauses: list[dict[str, Any]] = [
        {"term": {"library.keyword": library}},
        {"term": {"base.keyword": base}},
        {
            "bool": {
                "should": [
                    build_field_should_clause("df_100", f"*{query}*"),
                    build_field_should_clause("df_700", f"*{query}*"),
                    build_field_should_clause(
                        "df_700", f"*{NameConverter.to_inverted_form(query)}*"
                    ),
                    build_field_should_clause(
                        "df_100", f"*{NameConverter.to_inverted_form(query)}*"
                    ),
                ],
                "minimum_should_match": 1,
            }
        },
    ]

    return {
        "size": size,
        "track_total_hits": True,
        "from": take_from,
        "query": {
            "bool": {
                "must": must_clauses,
            }
        },
    }


def build_autocomplete_payload(
    context: AutocompleteContext, library: str = "opendata"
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


def build_person_autocomplete_payload(
    context: AutocompletePersonContext,
) -> dict[str, Any]:
    payload = {
        "size": 0,
        "track_total_hits": True,
        "from": 0,
        "query": {
            "bool": {
                "must": [
                    {"term": {"library.keyword": "opendata"}},
                    {
                        "bool": {
                            "should": [
                                {"term": {"base.keyword": "AUT"}},
                                {"term": {"base.keyword": "NKC"}},
                                {"term": {"base.keyword": "SCK"}},
                                {"term": {"base.keyword": "SKC"}},
                            ],
                            "minimum_should_match": 1,
                        }
                    },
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
                                {
                                    "nested": {
                                        "path": "df_700",
                                        "query": {
                                            "bool": {
                                                "must": [
                                                    {
                                                        "wildcard": {
                                                            "df_700.a.keyword": {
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
                            ],
                            "minimum_should_match": 1,
                        }
                    },
                ]
            }
        },
        "aggs": {
            "df_100_nested": {
                "nested": {"path": "df_100"},
                "aggs": {
                    "only_matching_with_7": {
                        "filter": {
                            "bool": {
                                "must": [
                                    {
                                        "wildcard": {
                                            "df_100.a.keyword": {
                                                "value": f"{context.query}*",
                                                "case_insensitive": True,
                                            }
                                        }
                                    },
                                    {"exists": {"field": "df_100.7.keyword"}},
                                ]
                            }
                        },
                        "aggs": {
                            "df_100.a": {
                                "terms": {
                                    "field": "df_100.a.keyword",
                                    "size": context.limit,
                                },
                                "aggs": {
                                    "df_100.7": {
                                        "terms": {
                                            "field": "df_100.7.keyword",
                                            "size": context.limit,
                                        },
                                        "aggs": {
                                            "df_100.d": {
                                                "terms": {
                                                    "field": "df_100.d.keyword",
                                                    "size": context.limit,
                                                },
                                            }
                                        },
                                    }
                                },
                            }
                        },
                    },
                },
            },
            "df_700_nested": {
                "nested": {"path": "df_700"},
                "aggs": {
                    "only_matching_with_7": {
                        "filter": {
                            "bool": {
                                "must": [
                                    {
                                        "wildcard": {
                                            "df_700.a.keyword": {
                                                "value": f"{context}*",
                                                "case_insensitive": True,
                                            }
                                        }
                                    },
                                    {"exists": {"field": "df_700.7.keyword"}},
                                ]
                            }
                        },
                        "aggs": {
                            "df_700.a": {
                                "terms": {
                                    "field": "df_700.a.keyword",
                                    "size": context.limit,
                                },
                                "aggs": {
                                    "df_700.7": {
                                        "terms": {
                                            "field": "df_700.7.keyword",
                                            "size": context.limit,
                                        },
                                        "aggs": {
                                            "df_700.d": {
                                                "terms": {
                                                    "field": "df_700.d.keyword",
                                                    "size": context.limit,
                                                },
                                            }
                                        },
                                    }
                                },
                            }
                        },
                    }
                },
            },
        },
    }
    return payload


def build_dictionary_autocomplete_payload(
    context: AutocompleteDictionaryContext,
) -> dict[str, Any]:
    """
    Autocomplete for 650, 651 and 655

    """
    payload = {
        "size": 0,
        "track_total_hits": True,
        "from": 0,
        "query": {
            "bool": {
                "must": [
                    {"term": {"library.keyword": "mzk"}},
                    {"terms": {"base.keyword": ["MZK01", "MZK03", "MZK04"]}},
                    {
                        "nested": {
                            "path": context.field,
                            "query": {
                                "bool": {
                                    "must": [
                                        {
                                            "wildcard": {
                                                f"{context.field}.a.keyword": {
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
            f"{context.field}_nested": {
                "nested": {"path": context.field},
                "aggs": {
                    "only_matching": {
                        "filter": {
                            "wildcard": {
                                f"{context.field}.a.keyword": {
                                    "value": f"{context.query}*",
                                    "case_insensitive": True,
                                }
                            }
                        },
                        "aggs": {
                            f"{context.field}.a": {
                                "terms": {
                                    "field": f"{context.field}.a.keyword",
                                    "size": context.limit * 10,
                                },  # I'm taking more than the limit so that I can be sure that enough results survive the filtering
                                "aggs": {
                                    f"{context.field}.7": {
                                        "terms": {
                                            "field": f"{context.field}.7.keyword",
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
        get_anakon_elastic_url(),
        auth=get_auth(),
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


def anakon_search_dictionary_autocomplete(
    context: AutocompleteDictionaryContext,
) -> list[AutocompleteDictionarySuggestion]:
    """
    Autocomplete for fields 650, 651, 655

    """

    payload = build_dictionary_autocomplete_payload(context)
    response_dict = fetch_post_response(payload)
    buckets = (
        response_dict.get("aggregations", {})
        .get(f"{context.field}_nested", {})
        .get("only_matching", {})
        .get(f"{context.field}.a", {})
        .get("buckets", [])
    )
    results: list[AutocompleteDictionarySuggestion] = []
    for bucket in buckets:
        subfield_a_key = bucket.get("key")
        subfield_7_keys = [
            sub_bucket.get("key")
            for sub_bucket in bucket.get(f"{context.field}.7", {}).get("buckets", [])
        ]
        subfield_7_key = None
        if subfield_7_keys:
            subfield_7_key = subfield_7_keys[0]
        if context.dictionary == "czenas" and subfield_7_key is not None:
            results.append(
                AutocompleteDictionarySuggestion(a=subfield_a_key, id_7=subfield_7_key)
            )
        elif context.dictionary == "eczenas" and subfield_7_key is None:
            results.append(
                AutocompleteDictionarySuggestion(a=subfield_a_key, id_7=None)
            )
        if len(results) == context.limit:
            break
    return results


def record_id_starts_with_ignore_prefix(
    record_id: str, prefixes_to_ignore=AUTHORITY_ID_PREFIX_TO_SKIP
) -> bool:
    for prefix in prefixes_to_ignore:
        if record_id.lower().startswith(prefix.lower()):
            return True
    return False


def collect_unique_people(
    aggregation: dict, field_code: str, seen_ids: set[str]
) -> list[dict]:
    buckets = (
        aggregation.get(f"df_{field_code}_nested", {})
        .get("only_matching_with_7", {})
        .get(f"df_{field_code}.a", {})
        .get("buckets", [])
    )
    results = []
    for bucket in buckets:
        a_key = bucket.get("key")
        subfield_7_buckets = bucket.get(f"df_{field_code}.7", {}).get("buckets", [])
        for sub_bucket in subfield_7_buckets:
            subfield_7_key = sub_bucket.get("key")
            if (
                not subfield_7_key
                or subfield_7_key in seen_ids
                or record_id_starts_with_ignore_prefix(subfield_7_key)
            ):
                continue

            seen_ids.add(subfield_7_key)
            d_values = [
                d_bucket.get("key")
                for d_bucket in sub_bucket.get(f"df_{field_code}.d", {}).get(
                    "buckets", []
                )
                if d_bucket.get("key")
            ]
            if d_values:
                results.append({"a": a_key, "7": subfield_7_key, "d": d_values[0]})
            else:
                results.append({"a": a_key, "7": subfield_7_key, "d": None})
    return results


def anakon_search_person_autocomplete(
    context: AutocompletePersonContext,
) -> list[AutocompletePersonSuggestion]:
    """
    Autocomplete for fields 100 and 700
    """
    payload = build_person_autocomplete_payload(context)
    response_dict = fetch_post_response(payload)
    aggregations = response_dict.get("aggregations", {})
    seen_subfield_7 = set()
    results = []
    results.extend(collect_unique_people(aggregations, "100", seen_subfield_7))
    results.extend(collect_unique_people(aggregations, "700", seen_subfield_7))
    return results


def anakon_search_autocomplete(context: AutocompleteContext) -> AutocompleteResponse:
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
