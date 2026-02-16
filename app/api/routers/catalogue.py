import logging
from fastapi import (
    APIRouter,
    HTTPException,
    Path,
    Depends,
    Request,
    Query,
    Body,
    status,
)
from typing import Annotated
from app.schemas.user.user import UserInfo, UserPermission
from app.api.authz import PermissionChecker
from app.api.auth_operations import get_current_user
from pydantic import BaseModel, Field

from PyZ3950.zoom import Connection
from app.workflows.tasks.query_catalogues.query_LOC import (
    search_for_existing_records_LOC_paginated,
)
from app.workflows.tasks.query_catalogues.query_NKC import (
    search_for_existing_records_NKC_paginated,
    search_NKC_by_record_id,
)
from app.workflows.tasks.query_catalogues.query_SKC import (
    search_for_existing_records_SKC_paginated,
    search_SKC_by_SYS,
)

from app.workflows.tasks.query_catalogues.query_DNB import (
    search_for_existing_records_DNB_paginated,
)
from app.workflows.tasks.query_catalogues.query_SUDOC import (
    search_for_existing_records_SUDOC_paginated,
)
from app.api.deps import (
    get_AUT_zoom_connection,
    get_LOC_zoom_connection,
    get_SKC_zoom_connection,
    get_NKC_zoom_connection,
    get_SUDOC_zoom_connection,
)
from app.schemas.catalogues.z3950 import AUTAttribute
from app.workflows.tasks.query_catalogues.query_AUT import (
    search_for_person_AUT_paginated,
    filter_people_records_100_a,
    search_aut_by_id,
    search_aut_generic,
)
from app.workflows.tasks.query_catalogues.query_anakon import (
    search_for_person_AUT_anakon_paginated,
    anakon_search_autocomplete,
    AutocompleteResponse,
    AutoCompleteContext,
    AnakonOpendataBases,
)

from app.schemas.api.responses import (
    GetRecordByIdResponse,
    PaginatedMARCSearchResponse,
)
import os
from app.api.limiter import limiter

MINIO_PUBLIC_ENDPOINT = os.getenv("MINIO_PUBLIC_ENDPOINT")

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/catalogue", tags=["catalogue"])


class AUTSearchQuery(BaseModel):
    """Single attribute-value search query."""

    attribute: int = Field(
        description="Z39.50 attribute number (1=Personal name, 2=Corporate name, 3=Conference name, 12=ID, 21=Subject, 58=Geographic, 1035=Anywhere, etc.)"
    )
    value: str = Field(description="Search term for this attribute")


class AUTMultiSearchRequest(BaseModel):
    """Request model for multi-attribute search with AND logic."""

    queries: list[AUTSearchQuery] = Field(
        description="List of attribute-value pairs to search. All conditions will be combined with AND logic.",
        min_length=1,
    )


@router.get(
    "/anakon/autocomplete",
    response_model=AutocompleteResponse,
)
async def autocomplete_anakon(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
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
        list[AnakonOpendataBases], Query(description="the catalogue bases to search in")
    ] = ["SKC"],
):
    return anakon_search_autocomplete(
        AutoCompleteContext(
            query=query, field=field, subfield=subfield, limit=limit, bases=bases
        )
    )


@router.get(
    "/AUT/person-anakon/{person_name}",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def search_AUT_person_anakon(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    person_name: Annotated[
        str, Path(description="The name of the person to search for in AUT")
    ],
    field_100_a_minimal_similarity: Annotated[
        float | None,
        Query(
            ge=0.0,
            le=1.0,
            description="An optional filter for the minimal Levenshtein similarity between the searched name and the 100$a field in the AUT records.",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    """
    Search for people (AUT) by name.
    You can optionally filter results based on the similarity of the 100$a field to the searched name.

        Pagination parameters:
        - `page`: Page number (1-indexed, default: 1)
        - `limit`: Records per page (1-100, default: 10)
    """

    people_records, query_str, total = search_for_person_AUT_anakon_paginated(
        person_name, page=page, limit=limit
    )
    if total == 0:
        logger.error(f"No people found matching '{person_name}'")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No people found matching '{person_name}'",
        )

    if field_100_a_minimal_similarity is not None:
        people_records = filter_people_records_100_a(
            people_records, person_name, field_100_a_minimal_similarity
        )

    if not people_records:
        logger.error(f"No people found matching '{person_name}'")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No people found matching '{person_name}'",
        )

    total_pages = (total + limit - 1) // limit
    has_next = page < total_pages
    has_prev = page > 1

    logger.info(
        f"Found {len(people_records)} people matching '{person_name}' on page {page}/{total_pages} (total: {total})"
    )
    return {
        "records": people_records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }


@router.get(
    "/AUT/person/{person_name}",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def search_AUT_person(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    AUT_connection: Annotated[Connection, Depends(get_AUT_zoom_connection)],
    person_name: Annotated[
        str, Path(description="The name of the person to search for in AUT")
    ],
    field_100_a_minimal_similarity: Annotated[
        float | None,
        Query(
            ge=0.0,
            le=1.0,
            description="An optional filter for the minimal Levenshtein similarity between the searched name and the 100$a field in the AUT records.",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    """
    Search for people (AUT) by name.
    You can optionally filter results based on the similarity of the 100$a field to the searched name.

        Pagination parameters:
        - `page`: Page number (1-indexed, default: 1)
        - `limit`: Records per page (1-100, default: 10)
    """

    people_records, query_str, total = search_for_person_AUT_paginated(
        AUT_connection, person_name, page=page, limit=limit
    )
    if total == 0:
        logger.error(f"No people found matching '{person_name}'")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No people found matching '{person_name}'",
        )

    if field_100_a_minimal_similarity is not None:
        people_records = filter_people_records_100_a(
            people_records, person_name, field_100_a_minimal_similarity
        )

    if not people_records:
        logger.error(f"No people found matching '{person_name}'")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No people found matching '{person_name}'",
        )

    total_pages = (total + limit - 1) // limit
    has_next = page < total_pages
    has_prev = page > 1

    logger.info(
        f"Found {len(people_records)} people matching '{person_name}' on page {page}/{total_pages} (total: {total})"
    )
    return {
        "records": people_records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }


@router.get(
    "/AUT/record/{record_id}",
    response_model=GetRecordByIdResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def get_AUT_record_by_id(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    AUT_connection: Annotated[Connection, Depends(get_AUT_zoom_connection)],
    record_id: Annotated[str, Path(description="The ID of the AUT record to retrieve")],
):
    """
    Retrieve a specific AUT record by its ID.
    """
    record = search_aut_by_id(AUT_connection, record_id)
    if not record:
        logger.error(f"AUT record with ID '{record_id}' not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"AUT record with ID '{record_id}' not found",
        )

    return {"record": record}


@router.post(
    "/AUT/search",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def search_AUT_multi(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    AUT_connection: Annotated[Connection, Depends(get_AUT_zoom_connection)],
    search_request: AUTMultiSearchRequest = Body(
        ...,
        example={
            "queries": [
                {"attribute": 1, "value": "Čapek"},
                {"attribute": 5010, "value": "1890"},
            ]
        },
    ),
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    """
        Search in the AUT catalogue with multiple attributes combined with AND.

        Example: Find a person named "Čapek" born in "1890":
        ```json
        {
            "queries": [
                {"attribute": 1, "value": "Čapek"},
                {"attribute": 5010, "value": "1890"}
            ]
        }
        ```

        Pagination parameters:
        - `page`: Page number (1-indexed, default: 1)
        - `limit`: Records per page (1-100, default: 10)

        Supported attributes:
         Hodnota  Popis
          -----   -------------------------
            1     Osobní jméno
            2     Název korporace
            3     Název konference
            6     Unifikovaný název
           12     Identifikační číslo
           21     Předmětové heslo
           58     Geografické jméno
         1003     Osobní jméno
         1004     Osobní jméno
         1005     Název korporace
         1006     Název konference
         1007     Standardní identifikátor
         1032     Systémové číslo
         1035     Kdekoliv (všechna pole)
         2000     Zpracováno
         2001     Návrhy
         2003     Osobní jméno + ident. číslo (pouze pro rejstřík)
         2005     Název korp. / konf. + ident. číslo (pouze pro rejstřík)
         5005     Konspekt u předmětových hesel (pouze pro rejstřík)
         5010     Chronologický údaj
         5011     Formální deskriptor
         5015     Konspekt - vlastní heslo (spolehlivé jen pro slovní vyjádření)
         5059     Města pro staré tisky

    Dotaz Search s použitím atributů 1,2,3,1003,1004,1005,1006 je směrován do společného indexu jmenných autorit.
    Dotaz Search s použitím atributů 21,58,5010,5011 je směrován do společného indexu věcných autorit.

    """
    queries: list[tuple[AUTAttribute | int, str]] = [
        (q.attribute, q.value) for q in search_request.queries
    ]

    records, query_str, total = search_aut_generic(
        AUT_connection, queries=queries, page=page, limit=limit
    )

    if total == 0:
        query_desc = ", ".join(
            [f"attr={q.attribute}:'{q.value}'" for q in search_request.queries]
        )
        logger.warning(f"No records found in AUT for multi-query: {query_desc}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found for the given search criteria",
        )

    total_pages = (total + limit - 1) // limit  # Ceiling division
    has_next = page < total_pages
    has_prev = page > 1

    logger.info(
        f"Found {len(records)} records on page {page}/{total_pages} (total: {total}) for multi-attribute search"
    )

    return {
        "records": records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }


@router.get(
    "/AUT/all_fields",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def search_AUT_all_fields(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    AUT_connection: Annotated[Connection, Depends(get_AUT_zoom_connection)],
    query: Annotated[
        str,
        Query(
            description="The search term to look for in any field (1035 attribute == anywhere).",
        ),
    ],
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    """
    Search AUT by a generic query in all fields (1035 attribute == anywhere).
    Pagination parameters:

        - `page`: Page number (1-indexed, default: 1)
        - `limit`: Records per page (1-100, default: 10)

    """
    records, query_str, total = search_aut_generic(
        AUT_connection, queries=[(AUTAttribute.ANYWHERE, query)], page=page, limit=limit
    )

    if total == 0:
        logger.warning(f"No records found in AUT for anywhere query: '{query}'")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found for the given search criteria",
        )

    total_pages = (total + limit - 1) // limit
    has_next = page < total_pages
    has_prev = page > 1

    logger.info(
        f"Found {len(records)} records on page {page}/{total_pages} (total: {total}) for anywhere search '{query}'"
    )

    return {
        "records": records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }


@router.get(
    "/SKC/record/{SYS}",
    response_model=GetRecordByIdResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def get_SKC_record_by_SYS(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    SKC_connection: Annotated[Connection, Depends(get_SKC_zoom_connection)],
    SYS: Annotated[
        str,
        Path(description="The system number (SYS - 998) of the AUT record to retrieve"),
    ],
):
    """
    Retrieve a specific SKC record by its system number (SYS - 998).
    """
    record = search_SKC_by_SYS(SKC_connection, SYS)
    if not record:
        logger.error(f"SKC record with SYS '{SYS}' not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"SKC record with SYS '{SYS}' not found",
        )

    return {"record": record}


@router.get(
    "/SKC/search",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def search_SKC_records(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    SKC_connection: Annotated[Connection, Depends(get_SKC_zoom_connection)],
    title: Annotated[
        str | None,
        Query(
            description="Title of the book to search for in SKC catalogue",
        ),
    ] = None,
    authors: Annotated[
        list[str] | None,
        Query(
            description="List of authors of the searched book",
        ),
    ] = None,
    year: Annotated[
        int | None,
        Query(
            description="Publication year of the searched book",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    records, query_str, total = search_for_existing_records_SKC_paginated(
        SKC_connection, title=title, authors=authors, year=year, page=page, limit=limit
    )
    if total == 0:
        logger.error("No records found matching the given criteria in SKC catalogue")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found matching the given criteria in SKC catalogue",
        )
    total_pages = (total + limit - 1) // limit
    has_next = page < total_pages
    has_prev = page > 1
    logger.info(
        f"Found {len(records)} records matching the given criteria on page {page}/{total_pages} (total: {total}) in SKC catalogue"
    )
    return {
        "records": records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }


@router.get(
    "/NKC/search",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def search_NKC_records(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    NKC_connection: Annotated[Connection, Depends(get_NKC_zoom_connection)],
    title: Annotated[
        str | None,
        Query(
            description="Title of the book to search for in NKC catalogue",
        ),
    ] = None,
    authors: Annotated[
        list[str] | None,
        Query(
            description="List of authors of the searched book",
        ),
    ] = None,
    year: Annotated[
        int | None,
        Query(
            description="Publication year of the searched book",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    records, query_str, total = search_for_existing_records_NKC_paginated(
        NKC_connection, title=title, authors=authors, year=year, page=page, limit=limit
    )
    if total == 0:
        logger.error("No records found matching the given criteria in NKC catalogue")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found matching the given criteria in NKC catalogue",
        )
    total_pages = (total + limit - 1) // limit
    has_next = page < total_pages
    has_prev = page > 1
    logger.info(
        f"Found {len(records)} records matching the given criteria on page {page}/{total_pages} (total: {total}) in NKC catalogue"
    )
    return {
        "records": records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }


@router.get(
    "/NKC/record/{record_id}",
    response_model=GetRecordByIdResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
async def get_NKC_record_by_id(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    NKC_connection: Annotated[Connection, Depends(get_NKC_zoom_connection)],
    record_id: Annotated[str, Path(description="The ID of the NKC record to retrieve")],
):
    """
    Retrieve a specific NKC record by its ID.
    """
    record = search_NKC_by_record_id(NKC_connection, record_id)
    if not record:
        logger.error(f"NKC record with ID '{record_id}' not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"NKC record with ID '{record_id}' not found",
        )

    return {"record": record}


@router.get(
    "/LOC/search",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def search_LOC_records(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    LOC_connection: Annotated[Connection, Depends(get_LOC_zoom_connection)],
    title: Annotated[
        str | None,
        Query(
            description="Title of the book to search for in LOC catalogue",
        ),
    ] = None,
    authors: Annotated[
        list[str] | None,
        Query(
            description="List of authors of the searched book",
        ),
    ] = None,
    year: Annotated[
        int | None,
        Query(
            description="Publication year of the searched book",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    records, query_str, total = search_for_existing_records_LOC_paginated(
        LOC_connection, title=title, authors=authors, year=year, page=page, limit=limit
    )
    if total == 0:
        logger.error("No records found matching the given criteria in LOC catalogue")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found matching the given criteria in LOC catalogue",
        )
    total_pages = (total + limit - 1) // limit
    has_next = page < total_pages
    has_prev = page > 1
    logger.info(
        f"Found {len(records)} records matching the given criteria on page {page}/{total_pages} (total: {total}) in LOC catalogue"
    )
    return {
        "records": records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }


@router.get(
    "/DNB/search",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def search_DNB_records(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    title: Annotated[
        str | None,
        Query(
            description="Title of the book to search for in DNB (Deutsche Nationalbibliothek) catalogue",
        ),
    ] = None,
    authors: Annotated[
        list[str] | None,
        Query(
            description="List of authors of the searched book",
        ),
    ] = None,
    year: Annotated[
        int | None,
        Query(
            description="Publication year of the searched book",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    records, query_str, total = search_for_existing_records_DNB_paginated(
        title=title, authors=authors, year=year, page=page, limit=limit
    )
    if total == 0:
        logger.error("No records found matching the given criteria in DNB catalogue")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found matching the given criteria in DNB catalogue",
        )
    total_pages = (total + limit - 1) // limit
    has_next = page < total_pages
    has_prev = page > 1
    logger.info(
        f"Found {len(records)} records matching the given criteria on page {page}/{total_pages} (total: {total}) in DNB catalogue"
    )
    return {
        "records": records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }


@router.get(
    "/SUDOC/search",
    response_model=PaginatedMARCSearchResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
@limiter.limit("30/minute")
def search_SUDOC_records(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    SUDOC_connection: Annotated[Connection, Depends(get_SUDOC_zoom_connection)],
    title: Annotated[
        str | None,
        Query(
            description="Title of the book to search for in SUDOC catalogue",
        ),
    ] = None,
    authors: Annotated[
        list[str] | None,
        Query(
            description="List of authors of the searched book",
        ),
    ] = None,
    year: Annotated[
        int | None,
        Query(
            description="Publication year of the searched book",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Number of records per page (max 100)")
    ] = 10,
):
    records, query_str, total = search_for_existing_records_SUDOC_paginated(
        SUDOC_connection,
        title=title,
        authors=authors,
        year=year,
        page=page,
        limit=limit,
    )
    if total == 0:
        logger.error("No records found matching the given criteria in SUDOC catalogue")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found matching the given criteria in SUDOC catalogue",
        )
    total_pages = (total + limit - 1) // limit
    has_next = page < total_pages
    has_prev = page > 1
    logger.info(
        f"Found {len(records)} records matching the given criteria on page {page}/{total_pages} (total: {total}) in SUDOC catalogue"
    )
    return {
        "records": records,
        "query": query_str,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "has_next": has_next,
        "has_prev": has_prev,
    }
