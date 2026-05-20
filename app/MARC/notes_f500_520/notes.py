from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage


def assign_f500_note(note_text: str) -> MARCDataField:
    """
    Creates the MARC 500 field for general note information.

    Args:
        note_text (str): The text of the note to include in the MARC field.
    Returns:
        MARCDataField: The assigned MARC field
    """
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 500 pro poznámku: '{note_text}'.",
    )
    candidate = MARCFieldCandidate(
        provenance=[step_assignment],
        is_extracted=False,
        score=1.0,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=[MARCSubfield(code="a", value=note_text.strip())],
        ),
    )

    field = MARCDataField(
        MARC_code="500",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field


def assign_f520_resume(a_value: str, ind_1: str) -> MARCDataField:
    """
    Assigns the MARC 520 field for summary information based on the provided summary text and first indicator.

    Args:
        a_value: The summary text for subfield $a
        ind_1: The first indicator value indicating the type of summary (e.g., "1" for summary, "2" for abstract)
    Returns:
        MARCDataField object representing the assigned 520 field with summary information
    """
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 520 pro resumé s indikátorem {ind_1}.",
    )
    subfields = [MARCSubfield(code="a", value=a_value.strip())]

    candidate = MARCFieldCandidate(
        provenance=[step_assignment],
        is_extracted=False,
        score=1.0,
        MARC_representation=MARCFieldValue(
            ind1=ind_1,
            ind2=None,
            subfields=subfields,
        ),
    )
    field = MARCDataField(
        MARC_code="520",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field
