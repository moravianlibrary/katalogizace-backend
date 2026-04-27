from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage


def assign_f655_genre(
    a_value: str, two_value: str | None, seven_value: str | None
) -> MARCDataField:
    """
    Assigns the MARC 655 field for genre information based on the provided genre name and authority control subfields.

    Args:
        a_value: The main genre term for subfield $a
        two_value: The source of heading or term for subfield $2 (e.g., "czenas")
        seven_value: The authority record control number or standard number for subfield $7
    Returns:
        MARCDataField object representing the assigned 655 field with genre information
    """
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 655 pro žánr '{a_value}' s autoritní kontrolou.",
    )
    subfields = [
        MARCSubfield(code="a", value=a_value.strip()),
    ]
    if two_value:
        subfields.append(MARCSubfield(code="2", value=two_value.strip()))
    if seven_value:
        subfields.append(MARCSubfield(code="7", value=seven_value.strip()))

    candidate = MARCFieldCandidate(
        provenance=[step_assignment],
        is_extracted=False,
        score=1.0,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=subfields,
        ),
    )
    field = MARCDataField(
        MARC_code="655",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field
