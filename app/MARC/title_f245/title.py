import logging
from typing import Optional

from app.MARC.helpers import count_non_ordering_characters
from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.catalogues.authority import ResponsiblePerson, Role
from app.schemas.workflow.provenance import Step, StepKind, Stage
from app.schemas.workflow.title_normalization import TitleNormalization


def f245_title_responsibility_statement(
    responsible_persons: list[ResponsiblePerson],
    authors_responsibility_statement: str | None
) -> Optional[MARCSubfield]:
    """
    Constructs the subfield $c (responsibility statement) for the MARC 245 field based on the list of responsible persons and their roles.

    Args:
        responsible_persons: List of ResponsiblePerson objects representing the people responsible for the work and their roles.
    Returns:
        Optional[MARCSubfield]: A MARCSubfield object for $c with the constructed responsibility statement, or None if there are no responsible persons.
    """
    responsibility_parts = []

    if authors_responsibility_statement is not None:
        responsibility_parts.append(authors_responsibility_statement)
    else:
        authors_names = [
            person.lemmatized_name
            for person in responsible_persons
            if Role.AUTHOR in person.roles
        ]
        authors_str = ", ".join(authors_names)
        if authors_str:
            responsibility_parts.append(authors_str)

    other_contributors = []
    editors_names = [
        person.lemmatized_name
        for person in responsible_persons
        if Role.EDITOR in person.roles
    ]
    editors_str = ", ".join(editors_names)
    if editors_str:
        other_contributors.append(
            f"editor {editors_str}"
            if len(editors_names) == 1
            else f"editoři {editors_str}"
        )

    translators_names = [
        person.lemmatized_name
        for person in responsible_persons
        if Role.TRANSLATOR in person.roles
    ]
    translators_str = ", ".join(translators_names)
    if translators_str:
        other_contributors.append(f"překlad {translators_str}")

    illustrators_names = [
        person.lemmatized_name
        for person in responsible_persons
        if Role.ILLUSTRATOR in person.roles
    ]
    illustrators_str = ", ".join(illustrators_names)
    if illustrators_str:
        other_contributors.append(f"ilustrace {illustrators_str}")

    if other_contributors:
        responsibility_parts.extend(other_contributors)

    if responsibility_parts:
        responsibility_statement = " ; ".join(responsibility_parts)
        return MARCSubfield(code="c", value=responsibility_statement)
    return None


def _apply_f245_punctuation(subfields: list[MARCSubfield]) -> None:
    """Apply proper punctuation to MARC 245 subfields according to RDA rules.


    **Podpole $a** končí **tečkou**, pokud následuje číslo části ($n) nebo název části ($p).
    **Podpole $a** končí **rovnítkem** (před rovnítkem je jedna mezera), pokud následuje souběžný název ($b).
    **Podpole $a** končí **dvojtečkou** (před dvojtečkou je jedna mezera), pokud následuje další názvová informace ($b).
    **Podpole $a** končí **středníkem** (před středníkem je jedna mezera), pokud následuje název dalšího díla téhož autora ($b).
    **Podpole $a** končí **lomítkem** (před lomítkem je jedna mezera), pokud následuje první údaj o odpovědnosti ($c).

    **Podpole $b** končí **tečkou**, pokud následuje číslo části ($n) nebo název části ($p).
    **Podpole $b** končí **lomítkem** (před lomítkem je jedna mezera), pokud následuje první údaj o odpovědnosti ($c).
    **Podpole $b** není opakovatelné, proto se opakované údaje od sebe oddělují předepsanou interpunkcí v rámci podpole - souběžné názvy rovnítkem s oboustrannou mezerou, další následující názvy středníkem s oboustrannou mezerou, další názvové informace dvojtečkou s oboustrannou mezerou.
    **Podpole $c** není opakovatelné, proto se opakované údaje od sebe oddělují předepsanou interpunkcí v rámci podpole - souběžné údaje o odpovědnosti rovnítkem, opakované další údaje o odpovědnosti středníkem, další název díla jiného autora od prvního údaje o odpovědnosti tečkou a dvěma mezerami.

    Podrobnější (alternativní) číslování se uvádí v jednom podpoli **$n**.
    **Podpole $n** končí **čárkou**, pokud za ním následuje název části/sekce díla ($p).
    **Podpole $p** končí **lomítkem**, pokud za ním následuje podpole $c.
    **Podpole $n a $p** jsou opakovatelná, pokud následují za podpolem $a, $b, $n nebo $p.

    Obecně platí, že podpole nekončí interpunkcí, pokud nenásleduje žádné další podpole.

    Args:
        subfields: List of MARCSubfield objects to punctuate in place

    Returns:
        None (the subfields are modified in place)
    """
    for i in range(len(subfields)):
        current = subfields[i]

        value = current.value.rstrip()
        while value and value[-1] in ".,;:=/":
            value = value.rstrip(".,;:=/").rstrip()

        next_subfield = subfields[i + 1] if i + 1 < len(subfields) else None
        next_code = next_subfield.code if next_subfield else None

        if current.code == "a":
            if next_code in ["n", "p"]:
                value = value + "."
            elif next_code == "b":
                value = value + " :"
            elif next_code == "c":
                value = value + " /"

        elif current.code == "b":
            if next_code in ["n", "p"]:
                value = value + "."
            elif next_code == "c":
                value = value + " /"

        elif current.code == "n":
            if next_code == "p":
                value = value + ","

        elif current.code == "p":
            if next_code in ["n", "p"]:
                value = value + "."
            elif next_code == "c":
                value = value + " /"

        current.value = value


def assign_f245_title(
    title: str | None,
    subtitle: str | None,
    authors_responsibility_statement: str | None,
    normalized_title_info: TitleNormalization | None,
    responsible_persons: list[ResponsiblePerson],
    steps_title_normalization: list[Step],
) -> Optional[MARCDataField]:
    """
    Assigns the MARC 245 field for title information based on the extracted bibliography data, including title, subtitle, original title, and responsible persons for the responsibility statement $c.

    Args:
        extracted_bib_data: The extracted bibliography data containing title information
        normalized_title_info: Normalized title information (title, subtitle, original title)
        responsible_persons: List of ResponsiblePerson objects for constructing the responsibility statement
        steps_title_normalization: List of provenance steps related to title normalization to include in the candidate
    Returns:
        Optional[MARCDataField]: The assigned MARC 245 field or None if no title was extracted
    """
    if title is None:
        logging.warning("NO TITLE WAS EXTRACTED")
        return None

    steps = []

    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"Název '{title}' extrahován z fotografií pomocí vLLM.",
    )
    steps.append(step_extraction)
    title = title.strip()
    if normalized_title_info and normalized_title_info.title:
        title = normalized_title_info.title

    subtitle = subtitle
    if subtitle and normalized_title_info and normalized_title_info.subtitle:
        subtitle = normalized_title_info.subtitle

    normalized_original_title = (
        normalized_title_info.original_title if normalized_title_info else None
    )

    has_main_entry = any(
        person for person in responsible_persons if Role.AUTHOR in person.roles
    )
    ind1 = "1" if has_main_entry else "0"

    ind2 = count_non_ordering_characters(title)


    subfields = []

    subfields.append(MARCSubfield(code="a", value=title))

    b_value = None
    if subtitle:
        b_value = subtitle
        if normalized_original_title:
            b_value += f" = {normalized_original_title}"
    elif normalized_original_title:
        b_value = normalized_original_title

    if b_value:
        subfields.append(MARCSubfield(code="b", value=b_value))

    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 245 pro název: '{title}'.",
    )
    steps.extend(steps_title_normalization)
    steps.append(step_assignment)

    responsibility_statement_subfield = f245_title_responsibility_statement(
        responsible_persons,
        authors_responsibility_statement
    )
    if responsibility_statement_subfield:
        subfields.append(responsibility_statement_subfield)

    _apply_f245_punctuation(subfields)

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(ind1=ind1, ind2=ind2, subfields=subfields),
    )

    field = MARCDataField(
        MARC_code="245",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field
