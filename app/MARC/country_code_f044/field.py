from app.MARC.country_code_f044.country_code import CountryCodeAssignment
from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage


async def assign_f044_country_code(
    country_code_assignments: list[CountryCodeAssignment],
) -> MARCDataField | None:
    """
    Creates the MARC 044 field for country code based on place of publishing.
    Args:
        country_code_assignments: a list of objects containing places (cities) and their assigned MARC country code 
    Returns:
        MARCDataField object representing the 044 field
    """
    if not country_code_assignments:
        return None

    country_codes = {assignment.marc_code for assignment in country_code_assignments}
    publishing_places = [assignment.place for assignment in country_code_assignments]

    if (
        not country_codes or len(country_codes) == 1
    ):  # MARC 044 is only for multiple countries, it will be in 008 15-17 otherwise
        return None

    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"Kódy zemí '{', '.join(country_codes)}' extrahovány z míst vydání '{', '.join(publishing_places)}' pomocí vyhledávání v databázi měst.",
    )
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 044 pro kódy zemí vydání: '{', '.join(country_codes)}'.",
    )

    subfields = [MARCSubfield(code="a", value=code) for code in country_codes]

    candidate = MARCFieldCandidate(
        provenance=[step_extraction, step_assignment],
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=subfields,
        ),
    )

    field = MARCDataField(
        MARC_code="044",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field
