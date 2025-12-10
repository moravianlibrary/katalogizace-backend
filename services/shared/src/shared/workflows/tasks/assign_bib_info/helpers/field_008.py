import polars as pl
from typing import Optional


def assign_country_code(
    cities_MARC_lookup: pl.DataFrame, city_name: Optional[str]
) -> str:
    """
    Assign MARC country code for positions 15-17 in field 008 based on city name.

    Args:
        cities_MARC_lookup: Polars DataFrame with city names and corresponding MARC country codes.
        city_name: Name of the city to look up.
    Returns:
        MARC country code (3 characters) or '   ' (3 spaces) if not
        found.
    """
    if city_name is None:
        return "   "
    city_match = cities_MARC_lookup.filter(pl.col("city_name") == city_name).sort(
        pl.col("population"), descending=True
    )

    if len(city_match) == 0:
        return "   "
    MARC_code = city_match["marc_code"][0]
    if MARC_code:
        print(f"Assigned MARC country code '{MARC_code}' for city '{city_name}'")
        return MARC_code.ljust(3)[:3]
    return "   "
