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
    convert_marc_dict_to_existing_record_model,
    search_for_person_AUT,
    filter_people_records_100_a,
    search_aut_by_id,
    search_aut_generic,
)

from shared.models.api.responses import (
    SearchAuthorByNameResponse,
    GetAuthorByIdResponse,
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


@router.get("/AUT/person/{person_name}", response_model=SearchAuthorByNameResponse)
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
):
    """
    Search for people (AUT) by name.
    """

    people, query_str = search_for_person_AUT(AUT_connection, person_name)
    if field_100_a_minimal_similarity is not None:
        people = filter_people_records_100_a(
            people, person_name, field_100_a_minimal_similarity
        )
    logger.info(f"Found {len(people)} people matching '{person_name}'")

    if not people:
        logger.error(f"No people found matching '{person_name}'")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No people found matching '{person_name}'",
        )

    people_records = []
    for record_dict in people:
        record_id = record_dict.get("fields", [{}])[0].get("001", "")
        existing_marc_record = convert_marc_dict_to_existing_record_model(
            record_dict, record_id
        )
        people_records.append(existing_marc_record)
    return {"records": people_records, "query": query_str}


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
    record_dict = search_aut_by_id(AUT_connection, record_id)
    if not record_dict:
        logger.error(f"AUT record with ID '{record_id}' not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"AUT record with ID '{record_id}' not found",
        )

    record_id = record_dict.get("fields", [{}])[0].get("001", "")
    existing_marc_record = convert_marc_dict_to_existing_record_model(
        record_dict, record_id
    )
    return {"record": existing_marc_record}


# TODO: pagination - when there are too many results, the whole call takes too long
@router.post("/AUT/search", response_model=SearchAuthorByNameResponse)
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
):
    """
        Advanced search in the AUT catalogue with multiple attributes combined with AND logic.

        This endpoint is for searching with multiple attribute-value pairs,
        where all conditions must be satisfied (AND).

        Example: Find a person named "Čapek" born in "1890":
        ```json
        {
            "queries": [
                {"attribute": 1, "value": "Čapek"},
                {"attribute": 5010, "value": "1890"}
            ]
        }
        ```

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

    records, query_str = search_aut_generic(AUT_connection, queries=queries)

    if not records:
        query_desc = ", ".join(
            [f"attr={q.attribute}:'{q.value}'" for q in search_request.queries]
        )
        logger.warning(f"No records found in AUT for multi-query: {query_desc}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found for the given search criteria",
        )

    marc_records = []
    for record_dict in records:
        record_id = record_dict.get("fields", [{}])[0].get("001", "")
        print(record_id)
        existing_marc_record = convert_marc_dict_to_existing_record_model(
            record_dict, record_id
        )
        marc_records.append(existing_marc_record)

    logger.info(f"Found {len(marc_records)} records for multi-attribute search")

    return {"records": marc_records, "query": query_str}


@router.get("/AUT/all_fields")
@limiter.limit("30/minute")
async def search_AUT_all_fields(
    request: Request,
    api_key: Annotated[str, Depends(get_api_key)],
    AUT_connection: Annotated[Connection, Depends(get_AUT_zoom_connection)],
    query: Annotated[
        str,
        Query(
            description="The search term to look for in any field (Anywhere / 1035 attribute).",
        ),
    ],
):
    """
    Search AUT by a generic query in all fields (Anywhere / 1035 attribute).
    """
    records, query_str = search_aut_generic(
        AUT_connection, queries=[(AUTAttribute.ANYWHERE, query)]
    )

    if not records:
        logger.warning(f"No records found in AUT for anywhere query: '{query}'")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No records found for the given search criteria",
        )

    marc_records = []
    for record_dict in records:
        record_id = record_dict.get("fields", [{}])[0].get("001", "")
        existing_marc_record = convert_marc_dict_to_existing_record_model(
            record_dict, record_id
        )
        marc_records.append(existing_marc_record)

    logger.info(f"Found {len(marc_records)} records for anywhere search '{query}'")

    return {"records": marc_records, "query": query_str}
