import logging
from .query_catalogues_helpers import search_by_isbn
from PyZ3950 import zoom

logger = logging.getLogger(__name__)


def validate_isbn(SKC_connection: zoom.Connection, isbn: str) -> bool:
    """
    Validate ISBN by searching the NKC catalog.

    Makes a Z39.50 API call to the SKC catalog to verify the ISBN exists.

    Args:
        isbn: The ISBN to validate (hyphens and spaces will be cleaned)

    Returns:
        bool: True if found in catalog, False otherwise
    """
    logger.info(f"Validating ISBN via NKC catalog: {isbn}")

    try:
        result = search_by_isbn(SKC_connection, isbn)
        is_valid = bool(result)

        if is_valid:
            logger.info(f"ISBN {isbn} validated successfully via catalog")
        else:
            logger.warning(f"ISBN {isbn} not found in catalog")

        return is_valid

    except Exception as e:
        logger.error(
            f"ISBN validation failed for {isbn} with error: {e}", exc_info=True
        )
        return False
