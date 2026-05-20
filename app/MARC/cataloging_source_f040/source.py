from typing import Optional

from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage


def assign_f040_cataloging_source(
    library_sigla: str,
    language_of_cataloging: str = "cze",
    cataloging_rules: str = "rda",
) -> Optional[MARCDataField]:
    """
    Creates the MARC 040 field for cataloging source information. Based on the provided library sigla.

    Args:
        library_sigla (str): The library sigla associated with the book.
    Returns:
        MARCDataField: The assigned MARC field
    """
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description="Přiřazení MARC pole 040. $b jazyk katalogizace 'cze', $e použita norma 'rda'.",
    )
    subfields = []
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 040 pro agenturu zajišťující katalogizaci: '{library_sigla}'. $b jazyk katalogizace '{language_of_cataloging}', $e použita norma '{cataloging_rules}'.",
    )
    subfield_a = MARCSubfield(code="a", value=library_sigla.strip())
    subfields.append(subfield_a)

    subfields.append(MARCSubfield(code="b", value=language_of_cataloging))
    subfields.append(MARCSubfield(code="e", value=cataloging_rules))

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
        MARC_code="040",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field
