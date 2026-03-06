from typing import Optional
from app.repositories.city_marc_repository import CityMARCRepository
import logging

logger = logging.getLogger(__name__)


async def assign_country_code(
    city_marc_repository: CityMARCRepository, city_name: Optional[str]
) -> str:
    """
    Assign MARC country code for positions 15-17 in field 008 based on city name.

    Args:
        city_marc_repository: CityMARCRepository instance for database lookup.
        city_name: Name of the city to look up.
    Returns:
        MARC country code (3 characters) or '   ' (3 spaces) if not
        found.
    """
    if city_name is None:
        return "   "

    marc_code = await city_marc_repository.get_country_code_by_city(city_name)

    logger.info(f"Assigning country code for city '{city_name}': '{marc_code}'")
    if marc_code:
        return marc_code.ljust(3)[:3]
    return "   "
