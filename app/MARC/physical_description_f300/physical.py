import math

from app.domain.enums.image import ImageCategory
from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.physical_description import PhysicalDescription
from app.schemas.workflow.provenance import Step, StepKind, Stage
from app.services.book_service import BookService


def assign_f300_illustrated() -> MARCDataField:
    """
    Assigns the MARC 300 field for illustrations based on whether the book has illustrations or not.

    For records that do not require physical description
    """
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description="Kniha má ilustrace, přiřazení $b ilustrace v MARC poli 300.",
    )
    subfield_b = MARCSubfield(code="b", value="ilustrace")

    candidate = MARCFieldCandidate(
        provenance=[step_assignment],
        is_extracted=False,
        score=1.0,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=[subfield_b],
        ),
    )
    field = MARCDataField(
        MARC_code="300",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field


async def assign_f300_physical_description(
    physical_description: PhysicalDescription,
    page_types: list[ImageCategory],
    illustrated: bool,
    book_service: BookService,
    book_id: int,
) -> MARCDataField | None:
    """
    Assigns the MARC 300 field for physical description based on the extracted physical description data. It also adds warnings to the book if certain information cannot be determined.

    Args:
        physical_description: The extracted physical description data for the book
        page_types: The list of page categories. Can be used to assign $e - doprovodny material
        illustrated: Boolean indicating if the book has illustrations
        book_service: The service for managing book data and warnings
        book_id: The ID of the book for which the field is being assigned

    Returns:
        Optional[MARCDataField]: The assigned MARC 300 field or None if no relevant data is provided
    """

    subfields = []
    steps = []
    subfield_a = None
    subfield_b = None
    subfield_c = None

    roman_page_number = (
        physical_description.last_page_number_roman.strip()
        if physical_description.last_page_number_roman
        else None
    )
    arabic_page_number = physical_description.last_page_number_arabic

    if arabic_page_number is not None or roman_page_number:
        if roman_page_number and arabic_page_number is not None:
            page_count_value = f"{roman_page_number}, {arabic_page_number} stran"
        elif arabic_page_number is not None:
            page_count_value = f"{arabic_page_number} stran"
        else:
            page_count_value = f"{roman_page_number} stran"

        step_extraction = Step(
            kind=StepKind.EXTRACTION,
            description=f"Fyzický popis: počet stran '{page_count_value}',  extrahován z fotografií pomocí vLLM.",
        )

        step_assignment = Step(
            kind=StepKind.ASSIGNMENT,
            description=f"Přiřazení MARC pole 300 pro fyzický popis ' počet stran: {page_count_value}'.",
        )
        steps = [step_extraction, step_assignment]
        subfield_a = MARCSubfield(code="a", value=page_count_value)
    else:
        await book_service.add_book_warning(
            book_id,
            "Fyzický popis (pole 300): počet stran (podpole $a) a nebylo možné určit.",
        )


    b_value = ""
    if illustrated:
        steps.append(
            Step(
                kind=StepKind.ASSIGNMENT,
                description="Kniha má ilustrátora, přiřazení $b ilustrace.",
            )
        )
        b_value="ilustrace"

    has_map = ImageCategory.MAP in page_types
    if has_map:
        steps.append(
            Step(
                kind=StepKind.ASSIGNMENT,
                description="Kniha obsahuje mapový doprovodný materiál, přiřazení podpole $b."
            )
        )
        b_value += "mapy" if not b_value else ", mapy"

    if b_value:
        subfield_b = MARCSubfield(code="b", value=b_value)


    if physical_description.height is None:
        await book_service.add_book_warning(
            book_id, "Fyzický popis (pole 300): rozměr (podpole $c) nebyl změřen."
        )
    else:
        height = physical_description.height
        height = math.ceil(height) if height >= 10.0 else math.floor(height * 10.0)
        unit = "cm" if height >= 10 else "mm"
        subfield_c = MARCSubfield(code="c", value=f"{height} {unit}")
        step_height_extraction = Step(
            kind=StepKind.EXTRACTION,
            description=f"Fyzický popis: výška '{physical_description.height}', změřena z fotografií.",
        )
        steps.append(step_height_extraction)

    if subfield_a is not None and subfield_b is not None:
        subfield_a.value += " :"

    if subfield_b is not None and subfield_c is not None:
        subfield_b.value += " ;"

    if subfield_a is not None and subfield_b is None and subfield_c is not None:
        subfield_a.value += " ;"

    for subfield in [subfield_a, subfield_b, subfield_c]:
        if subfield is not None:
            subfields.append(subfield)

    if not subfields:
        return None
    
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
        MARC_code="300",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field
