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
from app.workflows.tasks.query_catalogues.query_AUT import (
    filter_people_records_100_a,
    search_aut_by_id,
    search_for_person_AUT_paginated,
)
from app.workflows.tasks.query_catalogues.query_DNB import (
    search_for_existing_records_DNB_paginated,
)
from app.workflows.tasks.query_catalogues.query_LOC import (
    search_for_existing_records_LOC_paginated,
)
from app.workflows.tasks.query_catalogues.query_NKC import (
    search_NKC_by_record_id,
    search_for_existing_records_NKC_paginated,
)
from app.workflows.tasks.query_catalogues.query_SKC import (
    search_SKC_by_SYS,
    search_for_existing_records_SKC_paginated,
)
from app.workflows.tasks.query_catalogues.query_SUDOC import (
    search_for_existing_records_SUDOC_paginated,
)
from app.workflows.tasks.query_catalogues.query_anakon import (
    AnakonRequestError,
    anakon_search_autocomplete,
    anakon_search_dictionary_autocomplete,
    anakon_search_person_autocomplete,
    search_for_person_AUT_anakon_paginated,
)

logger = logging.getLogger(__name__)

SearchResult: TypeAlias = tuple[list[ExistingMARCRecord], str, int]


class BibliographicProvider(str, Enum):
    SKC = "skc"
    NKC = "nkc"
    LOC = "loc"
    DNB = "dnb"
    SUDOC = "sudoc"


class AuthorityProvider(str, Enum):
    AUT = "aut"


class CatalogueService:
    def autocomplete_anakon(self, context: AutocompleteContext) -> AutocompleteResponse:
        try:
            result = anakon_search_autocomplete(context)
        except AnakonRequestError as e:
            self._raise_http_upstream_error(e)

        return result

    def autocomplete_anakon_dictionary(
        self, context: AutocompleteDictionaryContext
    ) -> list[AutocompleteDictionarySuggestion]:
        try:
            result = anakon_search_dictionary_autocomplete(context)
        except AnakonRequestError as e:
            self._raise_http_upstream_error(e)
        return result

    def autocomplete_anakon_person(
        self, context: AutocompletePersonContext
    ) -> list[AutocompletePersonSuggestion]:
        try:
            result = anakon_search_person_autocomplete(context)
        except AnakonRequestError as e:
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
        skc_connection: Connection | None = None,
        nkc_connection: Connection | None = None,
        loc_connection: Connection | None = None,
        sudoc_connection: Connection | None = None,
    ) -> dict:
        if provider == BibliographicProvider.SKC:
            return self._search_records_paginated(
                source="SKC",
                search_fn=search_for_existing_records_SKC_paginated,
                title=title,
                authors=authors,
                year=year,
                page=page,
                limit=limit,
                fn_args=(self._require_connection(skc_connection, "SKC"),),
            )

        if provider == BibliographicProvider.NKC:
            return self._search_records_paginated(
                source="NKC",
                search_fn=search_for_existing_records_NKC_paginated,
                title=title,
                authors=authors,
                year=year,
                page=page,
                limit=limit,
                fn_args=(self._require_connection(nkc_connection, "NKC"),),
            )

        if provider == BibliographicProvider.LOC:
            return self._search_records_paginated(
                source="LOC",
                search_fn=search_for_existing_records_LOC_paginated,
                title=title,
                authors=authors,
                year=year,
                page=page,
                limit=limit,
                fn_args=(self._require_connection(loc_connection, "LOC"),),
            )

        if provider == BibliographicProvider.DNB:
            return self._search_records_paginated(
                source="DNB",
                search_fn=search_for_existing_records_DNB_paginated,
                title=title,
                authors=authors,
                year=year,
                page=page,
                limit=limit,
                fn_args=(),
            )

        if provider == BibliographicProvider.SUDOC:
            return self._search_records_paginated(
                source="SUDOC",
                search_fn=search_for_existing_records_SUDOC_paginated,
                title=title,
                authors=authors,
                year=year,
                page=page,
                limit=limit,
                fn_args=(self._require_connection(sudoc_connection, "SUDOC"),),
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported bibliographic provider '{provider}'",
        )

    def get_bibliographic_record(
        self,
        provider: BibliographicProvider,
        record_id: str,
        skc_connection: Connection | None = None,
        nkc_connection: Connection | None = None,
    ) -> dict:
        if provider == BibliographicProvider.SKC:
            record = search_SKC_by_SYS(
                self._require_connection(skc_connection, "SKC"), record_id
            )
            return {
                "record": self._require_record(
                    record=record,
                    detail=f"SKC record with SYS '{record_id}' not found",
                    log_message=f"SKC record with SYS '{record_id}' not found",
                )
            }

        if provider == BibliographicProvider.NKC:
            record = search_NKC_by_record_id(
                self._require_connection(nkc_connection, "NKC"), record_id
            )
            return {
                "record": self._require_record(
                    record=record,
                    detail=f"NKC record with ID '{record_id}' not found",
                    log_message=f"NKC record with ID '{record_id}' not found",
                )
            }

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Provider '{provider.value}' does not support record lookup by ID. "
                "Supported providers: skc, nkc"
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
        raise HTTPException(
            status_code=error.status_code,
            detail=error.detail,
        ) from error
