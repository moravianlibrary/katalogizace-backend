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

from pydantic import BaseModel, Field

from PyZ3950.zoom import Connection
from app.deps import get_AUT_zoom_connection, get_api_key
from shared.models.catalogues.z3950 import AUTAttribute
from shared.workflows.tasks.query_catalogues.query_catalogues_helpers import (
    search_for_person_AUT_paginated,
    filter_people_records_100_a,
    search_aut_by_id,
    search_aut_generic,
)

from shared.models.api.responses import (
    GetAuthorByIdResponse,
    PaginatedAuthorSearchResponse,
)
import os
from .limiter import limiter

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


@router.get("/AUT/person/{person_name}", response_model=PaginatedAuthorSearchResponse)
@limiter.limit("30/minute")
async def search_AUT_person(
    request: Request,
    api_key: Annotated[str, Depends(get_api_key)],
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


@router.get("/AUT/record/{record_id}", response_model=GetAuthorByIdResponse)
@limiter.limit("30/minute")
async def get_AUT_record_by_id(
    request: Request,
    api_key: Annotated[str, Depends(get_api_key)],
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


# TODO: pagination - when there are too many results, the whole call takes too long
@router.post("/AUT/search", response_model=PaginatedAuthorSearchResponse)
@limiter.limit("30/minute")
async def search_AUT_multi(
    request: Request,
    api_key: Annotated[str, Depends(get_api_key)],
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


@router.get("/AUT/all_fields", response_model=PaginatedAuthorSearchResponse)
@limiter.limit("30/minute")
async def search_AUT_all_fields(
    request: Request,
    api_key: Annotated[str, Depends(get_api_key)],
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
