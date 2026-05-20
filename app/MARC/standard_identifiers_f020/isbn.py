import logging
from typing import Optional

from PyZ3950 import zoom

from app.catalogue.query_records_caslin import validate_isbn
from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage

logger = logging.getLogger(__name__)


def create_isbn_field(
    isbn: str,
) -> MARCDataField:
    """
    Creates MARC 020 field for a VALID ISBN.
    Args:
        isbn: The extracted ISBN
    Returns:
        MARCDataField object representing the 020 field with the ISBN
    """
    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"ISBN '{isbn}' extrahováno z fotografií pomocí vLLM.",
    )
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 020 pro ISBN '{isbn}'.",
    )
    steps = [step_extraction, step_assignment]

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=[MARCSubfield(code="a", value=isbn.strip())],
        ),
    )

    return MARCDataField(
        MARC_code="020",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )


def assign_f020_isbn(
    connection: zoom.Connection,
    isbn: Optional[str],
) -> Optional[MARCDataField]:
    """
    Assigns the MARC 020 field for ISBN information. It first validates the extracted ISBN by searching the catalog, if valid, creates the MARCDataField for it.

    Args:
        connection: The Z39.50 connection to the catalog for validating the ISBN
        isbn: The extracted ISBN to validate and assign
    Returns:
        Optional[MARCDataField]: The assigned MARC 020 field if the ISBN is valid, otherwise None

    """
    if isbn is None:
        logger.debug("No ISBN found in extracted data")
        return None

    logger.info(f"Validating ISBN: {isbn}")

    if not validate_isbn(connection, isbn):
        logger.warning(f"ISBN validation failed for: {isbn}")
        return None

    logger.info(f"ISBN validated successfully: {isbn}")

    return create_isbn_field(isbn)
