from typing import Optional

from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage


def assign_f250_edition(
    edition: Optional[str],
    edition_responsibility: Optional[str],
) -> Optional[MARCDataField]:
    """
    Creates the MARC 250 field for edition information. Based on the extracted edition data.
    Args:
        edition: The edition information extracted from the book
        processed_image_names: List of processed image filenames for the book
    Returns:
        Optional[MARCDataField]: The assigned MARC field or None if edition is not provided
    """
    if edition is None and edition_responsibility is None:
        return None

    extraction_parts = []
    if edition:
        extraction_parts.append(f"vydání '{edition}'")
    if edition_responsibility:
        extraction_parts.append(f"odpovědnost k vydání '{edition_responsibility}'")
    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"{' a '.join(extraction_parts).capitalize()} extrahováno z fotografií pomocí vLLM.",
    )
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description="Přiřazení MARC pole 250 pro údaj o vydání.",
    )
    steps = [step_extraction, step_assignment]

    subfields = []
    if edition:
        subfields.append(MARCSubfield(code="a", value=edition.strip()))
    if edition_responsibility:
        subfields.append(MARCSubfield(code="b", value=edition_responsibility.strip()))

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=subfields,
        ),
    )
    field = MARCDataField(
        MARC_code="250",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field
