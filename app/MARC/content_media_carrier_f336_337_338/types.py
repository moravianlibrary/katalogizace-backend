from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage


def assign_f336_content_type() -> MARCDataField:
    """
    Assigns the MARC 336 field for content type information.
    Args:
    Returns:
        MARCDataField object representing the 336 field.
    """
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description="Přiřazení MARC pole 336 pro typ obsahu 'text'.",
    )
    candidate = MARCFieldCandidate(
        provenance=[step_assignment],
        is_extracted=False,
        score=1.0,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=[
                MARCSubfield(code="a", value="text"),
                MARCSubfield(code="b", value="txt"),
                MARCSubfield(code="2", value="rdacontent"),
            ],
        ),
    )
    field = MARCDataField(
        MARC_code="336",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field


def assign_f337_media_type() -> MARCDataField:
    """
    Assigns the MARC 337 field for media type information.
    Args:
    Returns:
        MARCDataField object representing the 337 field.
    """
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description="Přiřazení MARC pole 337 - typ média - bez média",
    )
    subfields = [
        MARCSubfield(code="a", value="bez média"),
        MARCSubfield(code="b", value="n"),
        MARCSubfield(code="2", value="rdamedia"),
    ]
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
        MARC_code="337",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field


def assign_f338_carrier_type() -> MARCDataField:
    """
    Assigns the MARC 338 field for carrier type information.
    Args:
    Returns:
        MARCDataField object representing the 338 field.

    """
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description="Přiřazení MARC pole 338 - typ nosiče - svazek",
    )
    subfields = [
        MARCSubfield(code="a", value="svazek"),
        MARCSubfield(code="b", value="nc"),
        MARCSubfield(code="2", value="rdacarrier"),
    ]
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
        MARC_code="338",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field
