from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from app.api.auth_operations import get_current_user
from app.api.authz import PermissionChecker
from app.api.deps import (
    get_AUT_zoom_connection,
    get_LOC_zoom_connection,
    get_NKC_zoom_connection,
    get_SKC_zoom_connection,
    get_SUDOC_zoom_connection,
)
from app.api.limiter import limiter
from app.schemas.api.responses import GetRecordByIdResponse, PaginatedMARCSearchResponse
from app.schemas.user.user import UserInfo, UserPermission
from app.services.catalogue_service import (
    AuthorityProvider,
    BibliographicProvider,
    CatalogueService,
)
from app.schemas.catalogues.anakon import (
    AnakonOpendataBases,
    AutocompleteContext,
    AutocompleteDictionarySuggestion,
    AutocompletePersonContext,
    AutocompletePersonSuggestion,
    AutocompleteResponse,
    AutocompleteDictionaryContext,
)

router = APIRouter(prefix="/catalogue/providers", tags=["catalogue"])


@router.get(
    "/anakon/autocomplete",
    response_model=AutocompleteResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def autocomplete_anakon(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    catalogue_service: Annotated[CatalogueService, Depends(CatalogueService)],
    query: Annotated[str, Query(description="The query you wish to search for")],
    field: Annotated[str, Query(description="The MARC field you wish to search in")],
    subfield: Annotated[
        str,
        Query(description="The MARC subfield within the field you wish to search in"),
    ],
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of results (max 100)")
    ] = 20,
    bases: Annotated[
        list[AnakonOpendataBases], Query(description="Catalogue bases to search in")
    ] = ["SKC"],
):
    return catalogue_service.autocomplete_anakon(
        AutocompleteContext(
            query=query,
            field=field,
            subfield=subfield,
            limit=limit,
            bases=bases,
        )
    )


@router.get(
    "/anakon/autocomplete/dictionary",
    response_model=list[AutocompleteDictionarySuggestion],
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def autocomplete_anakon_dictionary(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    catalogue_service: Annotated[CatalogueService, Depends(CatalogueService)],
    query: Annotated[str, Query(description="The query you wish to search for")],
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of results (max 100)")
    ] = 20,
    dictionary: Annotated[
        Literal["czenas", "eczenas"],
        Query(description="the dictionary you want to use"),
    ] = "czenas",
    field: Annotated[
        Literal["df_650", "df_651", "df_655"],
        Query(description="the dictionary you want to use"),
    ] = "df_650",
) -> list[AutocompleteDictionarySuggestion]:
    return catalogue_service.autocomplete_anakon_dictionary(
        AutocompleteDictionaryContext(
            query=query, limit=limit, dictionary=dictionary, field=field
        )
    )


@router.get(
    "/anakon/autocomplete/authority-names",
    response_model=list[AutocompletePersonSuggestion],
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def autocomplete_anakon_person_name(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    catalogue_service: Annotated[CatalogueService, Depends(CatalogueService)],
    query: Annotated[str, Query(description="The query you wish to search for")],
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of results (max 100)")
    ] = 20,
) -> list[AutocompletePersonSuggestion]:
    return catalogue_service.autocomplete_anakon_person(
        AutocompletePersonContext(query=query, limit=limit)
    )


@router.get(
    "/{provider}/records:search",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def search_provider_records(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    catalogue_service: Annotated[CatalogueService, Depends(CatalogueService)],
    provider: BibliographicProvider,
    title: Annotated[str | None, Query(description="Book title")] = None,
    authors: Annotated[list[str] | None, Query(description="Author names")] = None,
    year: Annotated[int | None, Query(description="Publication year")] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Records per page")] = 10,
):
    skc_connection = (
        get_SKC_zoom_connection() if provider == BibliographicProvider.SKC else None
    )
    nkc_connection = (
        get_NKC_zoom_connection() if provider == BibliographicProvider.NKC else None
    )
    loc_connection = (
        get_LOC_zoom_connection() if provider == BibliographicProvider.LOC else None
    )
    sudoc_connection = (
        get_SUDOC_zoom_connection() if provider == BibliographicProvider.SUDOC else None
    )

    return catalogue_service.search_bibliographic_records(
        provider=provider,
        title=title,
        authors=authors,
        year=year,
        page=page,
        limit=limit,
        skc_connection=skc_connection,
        nkc_connection=nkc_connection,
        loc_connection=loc_connection,
        sudoc_connection=sudoc_connection,
    )


@router.get(
    "/{provider}/records/{record_id}",
    response_model=GetRecordByIdResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def get_provider_record(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    catalogue_service: Annotated[CatalogueService, Depends(CatalogueService)],
    provider: BibliographicProvider,
    record_id: str,
):
    skc_connection = (
        get_SKC_zoom_connection() if provider == BibliographicProvider.SKC else None
    )
    nkc_connection = (
        get_NKC_zoom_connection() if provider == BibliographicProvider.NKC else None
    )

    return catalogue_service.get_bibliographic_record(
        provider=provider,
        record_id=record_id,
        skc_connection=skc_connection,
        nkc_connection=nkc_connection,
    )


@router.get(
    "/{provider}/authorities:search",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def search_provider_authorities(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    catalogue_service: Annotated[CatalogueService, Depends(CatalogueService)],
    provider: AuthorityProvider,
    person_name: Annotated[str, Query(description="Person name to search for")],
    backend: Annotated[
        Literal["z3950", "anakon"],
        Query(description="Backend for person_name search"),
    ] = "z3950",
    field_100_a_minimal_similarity: Annotated[
        float | None,
        Query(
            ge=0.0,
            le=1.0,
            description="Optional similarity filter for AUT 100$a",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Records per page")] = 10,
):
    needs_aut_connection = backend == "z3950"
    aut_connection = get_AUT_zoom_connection() if needs_aut_connection else None

    return catalogue_service.search_authority_records(
        provider=provider,
        person_name=person_name,
        backend=backend,
        field_100_a_minimal_similarity=field_100_a_minimal_similarity,
        page=page,
        limit=limit,
        aut_connection=aut_connection,
    )


@router.get(
    "/{provider}/authorities/{record_id}",
    response_model=GetRecordByIdResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def get_provider_authority(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    catalogue_service: Annotated[CatalogueService, Depends(CatalogueService)],
    provider: AuthorityProvider,
    record_id: str,
):
    return catalogue_service.get_authority_record(
        provider=provider,
        record_id=record_id,
        aut_connection=get_AUT_zoom_connection(),
    )
