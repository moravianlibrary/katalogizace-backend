import logging
from fastapi import (
    APIRouter,
    HTTPException,
    Path,
    Depends,
    Request,
    Query,
    status,
)
from typing import Annotated

from app.deps import get_api_key
from shared.workflows.tasks.query_catalogues.query_catalogues_helpers import (
    search_for_person_AUT,
    filter_people_records_100_a,
)
import os
from .limiter import limiter

MINIO_PUBLIC_ENDPOINT = os.getenv("MINIO_PUBLIC_ENDPOINT")

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/catalogue", tags=["catalogue"])


@router.get("/AUT/{person_name}")
@limiter.limit("30/minute")
async def search_AUT_person(
    request: Request,
    api_key: Annotated[str, Depends(get_api_key)],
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

    people, query_str = search_for_person_AUT(person_name)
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

    return {"records": people, "query": query_str}
