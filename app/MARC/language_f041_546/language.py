from typing import Optional

from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.domain.bibliography_extraction import PrintingStyle
from app.schemas.workflow.provenance import Step, StepKind, Stage


def assign_f041_language(
    language: Optional[str],
    translated_from: Optional[str],
    has_translation: bool,
) -> Optional[MARCDataField]:
    """
    Creates the MARC 041 field for language information. Based on the extracted language data.

    Args:
        language (Optional[str]): The language of the text.
        translated_from (Optional[str]): The original language if the text is a translation.
        processed_image_names (list[str]): List of processed image filenames for the book.
    Returns:
        Optional[MARCDataField]: The assigned MARC field or None if language is not provided
    """
    if language is None:
        return None

    if has_translation:
        # translated 041
        # ind = 1
        # $a kod jazyka textu
        # $h kod jazyka originalu
        original_language = translated_from if translated_from is not None else "und"

        step_extraction = Step(
            kind=StepKind.EXTRACTION,
            description=f"Jazyk textu '{language}' a původní jazyk '{original_language}' extrahovány z fotografií pomocí vLLM.",
        )
        step_assignment = Step(
            kind=StepKind.ASSIGNMENT,
            description=f"Přiřazení MARC pole 041 pro jazyk textu '{language}' a původní jazyk '{original_language}'.",
        )

        language_of_text = language.strip().lower()
        original_language = original_language.strip().lower()
        field = MARCDataField(
            MARC_code="041",
            repeatable=True,
            stage=Stage.DRAFT,
            candidates=[
                MARCFieldCandidate(
                    score=0.75,  # extraction default
                    is_extracted=True,
                    provenance=[step_extraction, step_assignment],
                    MARC_representation=MARCFieldValue(
                        ind1="1",
                        subfields=[
                            MARCSubfield(code="a", value=language_of_text),
                            MARCSubfield(code="h", value=original_language),
                        ],
                    ),
                )
            ],
        )
        return field
    


def get_546_language_note_from_printing_style(printing_style: PrintingStyle) -> str | None:
    # v retru katalogizatori pouzivaji typicky 'tisteno svabachem' i tehdy, pokud se jedna napriklad o frakturu
    # proto ted vsechno mapujeme na svabach
    note_by_printing_style: dict[PrintingStyle, str] = {
        PrintingStyle.SCHWABACHER: "Tištěno švabachem",
        PrintingStyle.FRAKTUR: "Tištěno švabachem",
        PrintingStyle.ROTUNDA: "Tištěno švabachem",
        PrintingStyle.GOTICOANTIQUA: "Tištěno švabachem",
        PrintingStyle.TEXTUR: "Tištěno švabachem",
        PrintingStyle.KURRENT: "Tištěno švabachem",
        PrintingStyle.GOTHIC: "Tištěno švabachem",
    }
    return note_by_printing_style.get(printing_style)


def assign_546_language_note_retro(printing_type: PrintingStyle | None) -> MARCDataField | None:
    if printing_type is None:
        return None
    language_note = get_546_language_note_from_printing_style(printing_type)
    if language_note is None: 
        return None
    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"Typ písma '{printing_type}' extrahován z fotografií"
    )
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Poznámka '{language_note}' přidána do pole 546"
    )
    subfields = [MARCSubfield(code="a", value=language_note)]

    candidate = MARCFieldCandidate(
        provenance=[step_extraction, step_assignment],
        is_extracted=False,
        score=1.0,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=subfields,
        ),
    )
    field = MARCDataField(
        MARC_code="546",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field




