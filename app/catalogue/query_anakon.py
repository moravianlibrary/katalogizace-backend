from typing import Any

import requests
from requests import HTTPError
from requests.auth import HTTPBasicAuth
from string import punctuation

from app.schemas.catalogues.anakon import (
    AggregationItem,
    AutocompleteContext,
    AutocompletePersonContext,
    AutocompletePersonSuggestion,
    AutocompleteDictionaryContext,
    AutocompleteDictionarySuggestion,
    AutocompleteResponse,
    FieldAggregationContext,
    FieldAggregationResponse,
    MatchingFieldItem,
)
from app.schemas.MARC.fields import MARCSubfield
from app.schemas.MARC.records import (
    ExistingMARCRecord,
    ExistingMARCRecordControlField,
    ExistingMARCRecordDataField,
)
from app.workflows.helpers.name_converter import NameConverter
from app.catalogue.query_AUT import (
    AUTHORITY_ID_PREFIX_TO_SKIP,
)
import logging
from app.core.settings import get_workflow_settings

logger = logging.getLogger(__name__)
workflow_settings = get_workflow_settings()

SOURCE = "Anakon"

MODE_SUFFIX_MAP = {
    "exact": "exact",
    "case_insensitive": "case_insensitive",
    "diacritics_insensitive": "diacritics_insensitive",
    "full": "full",
    "keyword": "keyword",
    "keyword_full": "keyword_full",
}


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



def _get_mode_suffix(mode: str) -> str:
    suffix = MODE_SUFFIX_MAP.get(mode)
    if not suffix:
        supported_modes = ", ".join(sorted(MODE_SUFFIX_MAP.keys()))
        raise ValueError(f"Unsupported mode '{mode}'. Supported modes: {supported_modes}")
    return suffix

def _build_target_field(path: str, subfield: str, mode: str) -> str:
    suffix = MODE_SUFFIX_MAP.get(mode)
    if not suffix:
        supported_modes = ", ".join(sorted(MODE_SUFFIX_MAP.keys()))
        raise ValueError(f"Unsupported mode '{mode}'. Supported modes: {supported_modes}")
    return f"{path}.{subfield}.{suffix}"

def _build_mode_field(path: str, subfield: str, mode: str) -> str:
    return f"{path}.{subfield}.{_get_mode_suffix(mode)}"

def _query_string_phrase(value: str) -> str:
    escaped = value.strip().replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'

def _build_query_string_clause(query: str, fields: list[str]) -> dict[str, Any]:
    if any(char in punctuation for char in query):
        query = _query_string_phrase(query)
    return {
        "query_string": {
            "query": query,
            "fields": fields,
            "default_operator": "AND",
            "analyze_wildcard": True,
        }
    }


def _build_bases_filter_clause(bases: list[str]) -> dict[str, Any]:
    clean_bases = [item.strip() for item in bases if item and item.strip()]
    if clean_bases:
        return {"terms": {"base.keyword": clean_bases}}
    raise ValueError("'bases' must contain at least one non-empty base.")


def build_AUT_search_payload(
    query: str,
    size: int,
    take_from: int,
    base: str = "AUT",
    library: str = "opendata",
    id_prefixes_to_exclude: list[str] | None = AUTHORITY_ID_PREFIX_TO_SKIP,
    query_mode: str = "full",
    id_mode: str = "keyword",
) -> dict[str, Any]:
    clean_prefixes = [p.strip() for p in (id_prefixes_to_exclude or []) if p.strip()]

    def build_field_should_clause(path: str, name_value: str) -> dict[str, Any]:
        field_a = _build_mode_field(path, "a", query_mode)
        field_7 = _build_mode_field(path, "7", id_mode)

        must_clauses_for_field: list[dict[str, Any]] = [
            {
                "nested": {
                    "path": path,
                    "query": {
                        "bool": {
                            "must": [
                                _build_query_string_clause(name_value, [field_a])
                            ]
                        }
                    },
                }
            }
        ]

        if clean_prefixes:
            must_not_prefixes = [
                _build_query_string_clause(f"{prefix}*", [field_7])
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
    context: AutocompleteContext,
    library: str = "opendata",
    query_mode: str = "full",
    aggregation_mode: str = "keyword",
) -> dict[str, Any]:
    field = (
        f"cf_{context.field}"
        if context.field in ["001", "003", "005", "006", "007", "008"]
        else f"df_{context.field}"
    )
    query_field = _build_mode_field(field, context.subfield, query_mode)
    aggregation_field = _build_mode_field(field, context.subfield, aggregation_mode)
    query_string_clause = _build_query_string_clause(f"{context.query}*", [query_field])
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
                            "query": {"bool": {"must": [query_string_clause]}},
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
                                "filter": {"bool": {"must": [query_string_clause]}},
                                "aggs": {
                                    "values": {
                                        "terms": {
                                            "field": aggregation_field,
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
    query_mode: str = "full",
    aggregation_mode: str = "keyword",
    id_mode: str = "keyword",
) -> dict[str, Any]:
    df_100_a_query = _build_mode_field("df_100", "a", query_mode)
    df_700_a_query = _build_mode_field("df_700", "a", query_mode)
    df_100_a_agg = _build_mode_field("df_100", "a", aggregation_mode)
    df_700_a_agg = _build_mode_field("df_700", "a", aggregation_mode)
    df_100_7_agg = _build_mode_field("df_100", "7", id_mode)
    df_700_7_agg = _build_mode_field("df_700", "7", id_mode)
    df_100_d_agg = _build_mode_field("df_100", "d", aggregation_mode)
    df_700_d_agg = _build_mode_field("df_700", "d", aggregation_mode)
    query_prefix = f"{context.query}*"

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
                                                    _build_query_string_clause(
                                                        query_prefix, [df_100_a_query]
                                                    )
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
                                                    _build_query_string_clause(
                                                        query_prefix, [df_700_a_query]
                                                    )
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
                                    _build_query_string_clause(query_prefix, [df_100_a_query]),
                                    {"exists": {"field": df_100_7_agg}},
                                ]
                            }
                        },
                        "aggs": {
                            "df_100.a": {
                                "terms": {
                                    "field": df_100_a_agg,
                                    "size": context.limit,
                                },
                                "aggs": {
                                    "df_100.7": {
                                        "terms": {
                                            "field": df_100_7_agg,
                                            "size": context.limit,
                                        },
                                        "aggs": {
                                            "df_100.d": {
                                                "terms": {
                                                    "field": df_100_d_agg,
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
                                    _build_query_string_clause(query_prefix, [df_700_a_query]),
                                    {"exists": {"field": df_700_7_agg}},
                                ]
                            }
                        },
                        "aggs": {
                            "df_700.a": {
                                "terms": {
                                    "field": df_700_a_agg,
                                    "size": context.limit,
                                },
                                "aggs": {
                                    "df_700.7": {
                                        "terms": {
                                            "field": df_700_7_agg,
                                            "size": context.limit,
                                        },
                                        "aggs": {
                                            "df_700.d": {
                                                "terms": {
                                                    "field": df_700_d_agg,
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
    query_mode: str = "full",
    aggregation_mode: str = "keyword",
    id_mode: str = "keyword",
) -> dict[str, Any]:
    """
    Autocomplete for 650, 651 and 655

    """
    field_a_query = _build_mode_field(context.field, "a", query_mode)
    field_a_agg = _build_mode_field(context.field, "a", aggregation_mode)
    field_7_agg = _build_mode_field(context.field, "7", id_mode)
    query_prefix = f"{context.query}*"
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
                                        _build_query_string_clause(query_prefix, [field_a_query])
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
                        "filter": {"bool": {"must": [_build_query_string_clause(query_prefix, [field_a_query])]}},
                        "aggs": {
                            f"{context.field}.a": {
                                "terms": {
                                    "field": field_a_agg,
                                    "size": context.limit * 10,
                                },  # I'm taking more than the limit so that I can be sure that enough results survive the filtering
                                "aggs": {
                                    f"{context.field}.7": {
                                        "terms": {
                                            "field": field_7_agg,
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


def build_field_terms_aggregation_payload(
    context: FieldAggregationContext,
    query_mode: str = "full",
    aggregation_mode: str = "keyword",
    contains: bool = True,
) -> dict[str, Any]:
    normalized_field = context.field
    if not normalized_field.startswith(("df_", "cf_")):
        normalized_field = f"df_{normalized_field}"


    query_text = f"*{context.query}*" if contains else f"{context.query}*"
    if any(char in punctuation for char in context.query):
        print("using match_phrase for query since it contains punctuation")
        query_text = _query_string_phrase(query_text)
    query_field = _build_mode_field(normalized_field, context.subfield, query_mode)
    aggregation_field = _build_mode_field(
        normalized_field, context.subfield, aggregation_mode
    )
    query_string_clause = _build_query_string_clause(query_text, [query_field])

    return {
        "size": 0,
        "track_total_hits": False,
        "from": 0,
        "query": {
            "bool": {
                "must": [
                    {"term": {"library.keyword": context.library}},
                    _build_bases_filter_clause(context.bases),
                    {
                        "nested": {
                            "path": normalized_field,
                            "query": {"bool": {"must": [query_string_clause]}},
                        }
                    },
                ]
            }
        },
        "aggs": {
            "query_aggregation": {
                "nested": {"path": normalized_field},
                "aggs": {
                    "only_matching": {
                        "filter": {"bool": {"must": [query_string_clause]}},
                        "aggs": {
                            "values": {
                                "terms": {
                                    "field": aggregation_field,
                                    "size": context.limit,
                                    "order": {"_count": "desc"},
                                }
                            }
                        },
                    }
                },
            }
        },
    }

def build_general_search_clause(
    search_term: str,
    field: str,
    subfield: str,
    mode: str,
    full_record: bool,
    wrap_wildcards: bool,
) -> dict[str, Any]:
    query = f"*{search_term}*" if wrap_wildcards else search_term

    if full_record:
        target_field = _build_target_field("_all_df", "*", mode).replace(".*.", ".")
        return _build_query_string_clause(query, [target_field])

    normalized_field = field[3:] if field.startswith("df_") else field
    path = f"df_{normalized_field}"
    target_field = _build_target_field(path, subfield, mode)
    return {
        "nested": {
            "path": path,
            "query": {
                "bool": {
                    "must": [
                        _build_query_string_clause(query, [target_field]),
                    ]
                }
            },
        }
    }

def _normalize_data_field_source(
    source_payload: dict[str, Any], path: str
) -> dict[str, Any]:
    nested_source = source_payload.get(path)
    if isinstance(nested_source, list):
        return nested_source[0] if nested_source else {}
    if isinstance(nested_source, dict):
        return nested_source
    return source_payload


def _build_data_field_from_source(
    field: str, source_payload: dict[str, Any]
) -> ExistingMARCRecordDataField:
    subfields: list[MARCSubfield] = []
    ind1 = ""
    ind2 = ""

    for subfield_code, value in source_payload.items():
        if subfield_code == "ind_1":
            ind1 = str(value).replace("_", "")
            continue
        if subfield_code == "ind_2":
            ind2 = str(value).replace("_", "")
            continue

        values = value if isinstance(value, list) else [value]
        for subfield_value in values:
            if subfield_value is not None:
                subfields.append(
                    MARCSubfield(code=subfield_code, value=str(subfield_value))
                )

    return ExistingMARCRecordDataField(
        tag=field.removeprefix("df_"),
        ind1=ind1,
        ind2=ind2,
        subfields=subfields,
    )


def _build_nested_subfield_clause(
    field: str,
    subfield: str,
    query: str,
    mode: str,
    wrap_wildcards: bool,
) -> dict[str, Any]:
    target_field = _build_mode_field(field, subfield, mode)
    if mode == "keyword" and wrap_wildcards:
        return {
            "wildcard": {
                target_field: {
                    "value": f"*{query}*",
                    "case_insensitive": True,
                }
            }
        }

    query_text = f"*{query}*" if wrap_wildcards else query
    return _build_query_string_clause(query_text, [target_field])


def _data_field_key(field: ExistingMARCRecordDataField) -> tuple:
    return (
        field.tag,
        field.ind1,
        field.ind2,
        tuple((subfield.code, subfield.value) for subfield in field.subfields),
    )


def anakon_search_matching_fields(
    field: str,
    subfield_queries: list[tuple[str, str]],
    bases: list[str],
    library: str = "opendata",
    mode: str = "keyword",
    wrap_wildcards: bool = True,
    take_from: int = 0,
    size: int = 10,
    inner_hits_size: int = 10,
) -> tuple[list[MatchingFieldItem], int]:
    if not subfield_queries:
        raise ValueError("'subfield_queries' must contain at least one condition.")

    normalized_field = field if field.startswith("df_") else f"df_{field}"
    inner_hits_name = f"matching_{normalized_field}"
    must_clauses = []
    for subfield, query in subfield_queries:
        must_clauses.append(
            _build_nested_subfield_clause(
                field=normalized_field,
                subfield=subfield,
                query=query,
                mode=mode,
                wrap_wildcards=wrap_wildcards,
            )
        )

    payload = {
        "size": size,
        "_source": False,
        "track_total_hits": True,
        "from": take_from,
        "query": {
            "bool": {
                "filter": [
                    {"term": {"library.keyword": library}},
                    _build_bases_filter_clause(bases),
                    {
                        "nested": {
                            "path": normalized_field,
                            "query": {"bool": {"must": must_clauses}},
                            "inner_hits": {
                                "name": inner_hits_name,
                                "size": inner_hits_size,
                                "_source": True,
                            },
                        }
                    },
                ]
            }
        },
    }
    response_dict = fetch_post_response(payload)
    matching_fields: dict[tuple, MatchingFieldItem] = {}
    total_count = 0
    for hit in response_dict.get("hits", {}).get("hits", []):
        inner_hits = (
            hit.get("inner_hits", {})
            .get(inner_hits_name, {})
            .get("hits", {})
            .get("hits", [])
        )
        for inner_hit in inner_hits:
            source_payload = _normalize_data_field_source(
                inner_hit.get("_source", {}), normalized_field
            )
            matching_field = _build_data_field_from_source(
                normalized_field, source_payload
            )
            key = _data_field_key(matching_field)
            if key in matching_fields:
                matching_fields[key].count += 1
                total_count += 1
            else:
                matching_fields[key] = MatchingFieldItem(
                    field=matching_field,
                    count=1,
                )
                total_count += 1
    return sorted(matching_fields.values(), key=lambda item: item.count, reverse=True), total_count


def anakon_general_search(
    search_term: str,
    bases: list[str],
    library: str = "opendata",
    field: str = "100",
    subfield: str = "a",
    mode: str = "full",
    full_record: bool = False,
    wrap_wildcards: bool = True,
    take_from: int = 100,
    size: int = 10,
) -> list[ExistingMARCRecord]:
    clean_bases = [item.strip() for item in bases if item and item.strip()]
    base_label = ",".join(clean_bases)
    payload = {
        "size": size,
        "track_total_hits": True,
        "from": take_from,
        "query": {
            "bool": {
                "must": [
                    {"term": {"library.keyword": library}},
                    _build_bases_filter_clause(bases),
                    build_general_search_clause(
                        search_term=search_term,
                        field=field,
                        subfield=subfield,
                        mode=mode,
                        full_record=full_record,
                        wrap_wildcards=wrap_wildcards,
                    ),
                ]
            }
        },
    }
    response_dict = fetch_post_response(payload)
    records = parse_hits(response_dict, base=base_label)
    return records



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


def anakon_aggregate_field_terms(
    context: FieldAggregationContext,
    query_mode: str = "full",
    aggregation_mode: str = "keyword",
    contains: bool = True,
) -> FieldAggregationResponse:
    payload = build_field_terms_aggregation_payload(
        context=context,
        query_mode=query_mode,
        aggregation_mode=aggregation_mode,
        contains=contains,
    )
    response_dict = fetch_post_response(payload)
    items = process_aggregation_items(
        response_dict=response_dict,
        aggregation_path=["query_aggregation", "only_matching", "values"],
    )
    return FieldAggregationResponse(
        query=context.query,
        field=context.field,
        subfield=context.subfield,
        items=items,
    )


def process_autocompletion_response(
    response_dict: dict[str, Any],
) -> list[AggregationItem]:
    total_doc_hits = response_dict.get("hits", {}).get("total", {}).get("value", None)
    if not total_doc_hits:
        return []

    return process_aggregation_items(
        response_dict=response_dict,
        aggregation_path=["sample", "query_aggregation", "only_matching", "values"],
    )


def process_aggregation_items(
    response_dict: dict[str, Any],
    aggregation_path: list[str],
) -> list[AggregationItem]:
    current_node: dict[str, Any] = response_dict.get("aggregations", {})
    for key in aggregation_path:
        current_node = current_node.get(key, {})

    buckets = current_node.get("buckets", [])
    if not buckets:
        return []

    hits: list[AggregationItem] = []
    for hit in buckets:
        hits.append(
            AggregationItem(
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
    records = parse_hits(response_dict, "AUT")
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

    records = parse_hits(response_dict, "AUT")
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

    def normalize_scalar(value: Any) -> str:
        if value is None:
            return ""
        return str(value)

    def iter_subfield_values(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [normalize_scalar(item) for item in value if item is not None]
        return [normalize_scalar(value)]

    control_fields = [
        ExistingMARCRecordControlField(tag=tag, value=normalize_scalar(value))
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
                    ind1 = normalize_scalar(value).replace("_", "")
                    continue
                if subfield_code == "ind_2":
                    ind2 = normalize_scalar(value).replace("_", "")
                    continue
                for normalized_value in iter_subfield_values(value):
                    subfields.append(
                        MARCSubfield(code=subfield_code, value=normalized_value)
                    )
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


def parse_hits(response_dict: dict[str, Any], base: str) -> list[ExistingMARCRecord]:
    hits = response_dict.get("hits", {}).get("hits", [])
    records: list[ExistingMARCRecord] = []
    for hit in hits:
        source_payload = hit.get("_source", {})
        records.append(build_marc_record(source_payload, base=base))
    return records



if __name__ == "__main__":
    from rich import print
    # I want all fields 264 (I don't want to get full records) where $a is "Brno" and $b is "Host"
    fields = anakon_search_matching_fields(
        field="264",
        subfield_queries=[("a", "Peterburg"), ("b", "Izdanije knižnago sklada Rodina"), ("c", "1891")],
        bases=["MZK01", "MZK03"],
        library="mzk",
    )
    print(fields)
