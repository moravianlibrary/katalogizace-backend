import logging
from enum import Enum
from typing import Callable, Literal, TypeAlias

from app.schemas.catalogues.anakon import (
    AutocompleteDictionaryContext,
    AutocompletePersonContext,
    AutocompletePersonSuggestion,
    AutocompleteResponse,
    AutocompleteContext,
    AutocompleteDictionarySuggestion,
)
from fastapi import HTTPException, status
from PyZ3950.zoom import Connection

from app.schemas.MARC.records import ExistingMARCRecord
from app.catalogue.query_AUT import (
    filter_people_records_100_a,
    search_aut_by_id,
    search_for_person_AUT_paginated,
)
from app.catalogue.query_SRU import (
    search_for_existing_records_SRU_paginated,
)
from app.catalogue.query_LOC import (
    search_for_existing_records_LOC_paginated,
)
from app.catalogue.query_NKC import (
    search_for_existing_records_NKC_paginated,
)
from app.catalogue.query_aleph_common import (
    search_by_record_id,
)
from app.catalogue.query_records_caslin import (
    search_by_SYS,
    search_for_existing_records_paginated,
)
from app.catalogue.query_SUDOC import (
    search_for_existing_records_SUDOC_paginated,
)
from app.catalogue.query_anakon import (
    AnakonRequestError,
    anakon_search_autocomplete,
    anakon_search_dictionary_autocomplete,
    anakon_search_person_autocomplete,
    search_for_person_AUT_anakon_paginated,
)

logger = logging.getLogger(__name__)

SearchResult: TypeAlias = tuple[list[ExistingMARCRecord], str, int]
SearchFn: TypeAlias = Callable[..., SearchResult]
RecordLookupFn: TypeAlias = Callable[[Connection, str, str], ExistingMARCRecord | None]


class BibliographicProvider(str, Enum):
    SKC = "SKC"
    NKC = "NKC"
    LOC = "LOC"
    DNB = "DNB"
    SUDOC = "SUDOC"
    MZK01 = "MZK01"
    MZK03 = "MZK03"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            normalized_value = value.upper()
            for member in cls:
                if member.value == normalized_value:
                    return member
        return None


class AuthorityProvider(str, Enum):
    AUT = "AUT"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            normalized_value = value.upper()
            for member in cls:
                if member.value == normalized_value:
                    return member
        return None


_BIBLIOGRAPHIC_SEARCH_HANDLERS: dict[
    BibliographicProvider, tuple[str, SearchFn, bool]
] = {
    BibliographicProvider.SKC: ("SKC", search_for_existing_records_paginated, True),
    BibliographicProvider.MZK01: ("MZK01", search_for_existing_records_paginated, True),
    BibliographicProvider.MZK03: ("MZK03", search_for_existing_records_paginated, True),
    BibliographicProvider.NKC: ("NKC", search_for_existing_records_NKC_paginated, True),
    BibliographicProvider.LOC: ("LOC", search_for_existing_records_LOC_paginated, True),
    BibliographicProvider.DNB: (
        "DNB",
        search_for_existing_records_SRU_paginated,
        False,  # DNB does not use z39.50 but SRU
    ),
    BibliographicProvider.SUDOC: (
        "SUDOC",
        search_for_existing_records_SUDOC_paginated,
        True,
    ),
}

_BIBLIOGRAPHIC_RECORD_LOOKUP_HANDLERS: dict[
    BibliographicProvider, tuple[str, RecordLookupFn, str]
] = {
    BibliographicProvider.SKC: ("SKC", search_by_SYS, "SYS"),
    BibliographicProvider.NKC: ("NKC", search_by_record_id, "ID"),
    BibliographicProvider.MZK01: ("MZK01", search_by_record_id, "ID"),
    BibliographicProvider.MZK03: ("MZK03", search_by_SYS, "SYS"),
}


class CatalogueService:
    def autocomplete_anakon(self, context: AutocompleteContext) -> AutocompleteResponse:
        try:
            result = anakon_search_autocomplete(context)
        except AnakonRequestError as e:
            logger.error(f"Anakon dictionary autocomplete request failed: {e}")
            self._raise_http_upstream_error(e)

        return result

    def autocomplete_anakon_dictionary(
        self, context: AutocompleteDictionaryContext
    ) -> list[AutocompleteDictionarySuggestion]:
        try:
            result = anakon_search_dictionary_autocomplete(context)
        except AnakonRequestError as e:
            logger.error(f"Anakon dictionary autocomplete request failed: {e}")
            self._raise_http_upstream_error(e)
        return result

    def autocomplete_anakon_person(
        self, context: AutocompletePersonContext
    ) -> list[AutocompletePersonSuggestion]:
        try:
            result = anakon_search_person_autocomplete(context)
        except AnakonRequestError as e:
            logger.error(f"Anakon dictionary autocomplete request failed: {e}")
            self._raise_http_upstream_error(e)
        return result

    def search_bibliographic_records(
        self,
        provider: BibliographicProvider,
        title: str | None,
        authors: list[str] | None,
        year: int | None,
        page: int,
        limit: int,
        connection: Connection | None = None,
    ) -> dict:
        handler = _BIBLIOGRAPHIC_SEARCH_HANDLERS.get(provider)
        if handler is not None:
            source, search_fn, requires_connection = handler
            fn_args = (
                (self._require_connection(connection, source),)
                if requires_connection
                else ()
            )
            return self._search_records_paginated(
                source=source,
                search_fn=search_fn,
                title=title,
                authors=authors,
                year=year,
                page=page,
                limit=limit,
                fn_args=fn_args,
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported bibliographic provider '{provider}'",
        )

    def get_bibliographic_record(
        self,
        provider: BibliographicProvider,
        record_id: str,
        connection: Connection | None = None,
    ) -> dict:
        handler = _BIBLIOGRAPHIC_RECORD_LOOKUP_HANDLERS.get(provider)
        if handler is not None:
            source, lookup_fn, record_id_label = handler
            record = lookup_fn(
                self._require_connection(connection, source), record_id, source
            )
            return {
                "record": self._require_record(
                    record=record,
                    detail=f"{source} record with {record_id_label} '{record_id}' not found",
                    log_message=(
                        f"{source} record with {record_id_label} '{record_id}' not found"
                    ),
                )
            }

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Provider '{provider.value}' does not support record lookup by ID. "
                "Supported providers: SKC, NKC, MZK01, MZK03"
            ),
        )

    def search_authority_records(
        self,
        provider: AuthorityProvider,
        page: int,
        limit: int,
        person_name: str | None = None,
        backend: Literal["z3950", "anakon"] = "z3950",
        field_100_a_minimal_similarity: float | None = None,
        aut_connection: Connection | None = None,
    ) -> dict:
        if provider != AuthorityProvider.AUT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported authority provider '{provider}'",
            )

        if person_name is not None:
            return self._search_aut_person(
                person_name=person_name,
                page=page,
                limit=limit,
                field_100_a_minimal_similarity=field_100_a_minimal_similarity,
                aut_connection=aut_connection,
                use_anakon=backend == "anakon",
            )

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one authority search criterion is required",
        )

    def get_authority_record(
        self,
        provider: AuthorityProvider,
        record_id: str,
        aut_connection: Connection | None,
    ) -> dict:
        if aut_connection is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Connection could not be made.",
            )
        if provider != AuthorityProvider.AUT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported authority provider '{provider}'",
            )

        record = search_aut_by_id(aut_connection, record_id)
        return {
            "record": self._require_record(
                record=record,
                detail=f"AUT record with ID '{record_id}' not found",
                log_message=f"AUT record with ID '{record_id}' not found",
            )
        }

    def _search_aut_person(
        self,
        person_name: str,
        page: int,
        limit: int,
        field_100_a_minimal_similarity: float | None,
        aut_connection: Connection | None,
        use_anakon: bool,
    ) -> dict:
        people_records = []
        query_str = person_name
        total = 0
        if use_anakon:
            try:
                people_records, query_str, total = (
                    search_for_person_AUT_anakon_paginated(
                        person_name, page=page, limit=limit
                    )
                )
            except AnakonRequestError as e:
                self._raise_http_upstream_error(e)
        else:
            people_records, query_str, total = search_for_person_AUT_paginated(
                self._require_connection(aut_connection, "AUT"),
                or_inverted=True,
                person_name=person_name,
                page=page,
                limit=limit,
                exclude_prefixes_serverside=True,
            )

        if not people_records:
            return self._build_paginated_response(
                records=[],
                query=query_str,
                total=total,
                page=page,
                limit=limit,
            )
        if field_100_a_minimal_similarity is not None:
            people_records = filter_people_records_100_a(
                people_records, person_name, field_100_a_minimal_similarity
            )

        return self._build_paginated_response(
            records=people_records,
            query=query_str,
            total=total,
            page=page,
            limit=limit,
        )

    def _search_records_paginated(
        self,
        source: str,
        search_fn: Callable[..., SearchResult],
        title: str | None,
        authors: list[str] | None,
        year: int | None,
        page: int,
        limit: int,
        fn_args: tuple,
    ) -> dict:
        records, query_str, total = search_fn(
            *fn_args,
            title=title,
            authors=authors,
            year=year,
            source=source,
            page=page,
            limit=limit,
        )

        self._raise_if_no_results(
            total=total,
            detail=f"No records found matching the given criteria in {source} catalogue",
            log_message=f"No records found matching the given criteria in {source} catalogue",
        )

        return self._build_paginated_response(
            records=records,
            query=query_str,
            total=total,
            page=page,
            limit=limit,
        )

    def _require_connection(
        self, connection: Connection | None, provider_name: str
    ) -> Connection:
        if connection is not None:
            return connection
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Missing connection for provider '{provider_name}'",
        )

    def _raise_if_no_results(
        self,
        total: int,
        detail: str,
        log_message: str,
        level: str = "error",
    ) -> None:
        if total != 0:
            return

        if level == "warning":
            logger.warning(log_message)
        else:
            logger.error(log_message)

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)

    def _require_record(self, record, detail: str, log_message: str):
        if record:
            return record
        logger.error(log_message)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)

    def _build_paginated_response(
        self,
        records: list[ExistingMARCRecord],
        query: str,
        total: int,
        page: int,
        limit: int,
    ) -> dict:
        total_pages = (total + limit - 1) // limit
        has_next = page < total_pages
        has_prev = page > 1

        return {
            "records": records,
            "query": query,
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "has_next": has_next,
            "has_prev": has_prev,
        }

    def _raise_http_upstream_error(self, error: AnakonRequestError) -> None:
        # if elastic returns an error, it means something went wrong on their side or with the request (e.g. timeout).
        # e.g. it might raise 401 when the keys are rotated or 500 when their service is down.
        # in any case, we want to log the error and return a 502 Bad Gateway to the client, since it's an error in the upstream service.
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=error.detail,
        ) from error
