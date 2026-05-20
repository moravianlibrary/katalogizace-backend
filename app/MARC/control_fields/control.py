from datetime import datetime

from app.MARC.country_code_f044.country_code import CountryCodePlacesAssignment
from app.schemas.MARC.fields import MARC008Field, MARCControlField
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.workflow.provenance import Step, StepKind, Stage


def assign_f003_control_number_identifier(
    MARC_organization_code: str,
) -> MARCControlField:
    """
    Creates the MARC 003 field for control number identifier based on the library's MARC organization code.
    Args:
        MARC_organization_code: The MARC organization code of the library
    Returns:
        MARCControlField object representing the 003 field
    """

    field_f003 = MARCControlField(
        MARC_code="003",
        stage=Stage.DRAFT,
        value=MARC_organization_code,
    )
    return field_f003


def assign_f005_current_date_time() -> MARCControlField:
    """
    Creates the MARC 005 field for current date and time.
    It needs to have 16 characters in the format YYYYMMDDHHMMSS.F.
    Returns:
        MARCControlField object representing the 005 field
    """
    current_datetime = str(datetime.now().strftime("%Y%m%d%H%M%S.%f")[:16])

    field_f005 = MARCControlField(
        MARC_code="005",
        stage=Stage.DRAFT,
        value=current_datetime,
    )
    return field_f005


async def assign_f008_control_field(
    extracted_bib_data: BibliographyRecord,
    country_codes_assignment: CountryCodePlacesAssignment | None,
) -> MARC008Field:
    """
    Creates the MARC 008 control field based on extracted bibliographic data.
    Args:
        extracted_bib_data: The extracted bibliographic data
        country_codes_assignment: The assigned MARC country codes for places of publishing
    Returns:
        MARC008Field object representing the 008 control field
    """
    step = Step(
        kind=StepKind.ASSIGNMENT,
        description="Přiřazení MARC pole 008 na základě extrahovaných bibliografických dat.",
    )
    language_code = "und"
    if extracted_bib_data.language:
        language_code = extracted_bib_data.language.strip().lower()[:3]

    place_code = "   "
    if country_codes_assignment and country_codes_assignment.places_assignment:
        place_code = country_codes_assignment.places_assignment[0].marc_code

    literary_form = "0"  # TODO

    illustrations = None
    if extracted_bib_data.illustrators:
        illustrations = "a"

    publication_year = extracted_bib_data.first_publication_year()
    copyright_year = extracted_bib_data.first_copyright_year()
    date_type = "s"
    date1 = publication_year
    date2 = None
    if publication_year is None and copyright_year is not None:
        date_type = "t"
        date1 = copyright_year
        date2 = copyright_year

    field_008 = MARC008Field(
        date_type=date_type,
        date_entered=datetime.now().strftime("%y%m%d"),
        date1=str(date1) if date1 else None,
        date2=str(date2) if date2 else None,
        place_of_publication=place_code,
        illustrations=illustrations,
        target_audience=" ",
        literary_form=literary_form,
        language=language_code,
        cataloging_source="o",
        provenance=[step],
        stage=Stage.DRAFT,
    )

    return field_008
