from app.MARC.helpers.article_matching import strip_initial_article
from app.schemas.domain.bibliography_extraction import ScriptSystem, BibliographyRecord, PublishingInfo, PublishingGroup
import logging
import re
from app.MARC.helpers.indicators import count_non_ordering_characters
from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.catalogues.authority import ResponsiblePerson, Role
from app.schemas.workflow.provenance import Step, StepKind, Stage
from app.schemas.workflow.title_normalization import TitleNormalization


def f245_title_responsibility_statement(
    authors_responsibility_statement: str
) -> MARCSubfield:
    """
    Constructs the subfield $c (responsibility statement) for the MARC 245 field.

    Args:
        authors_responsibility_statement
    Returns:
        MARCSubfield: A MARCSubfield object for $c with the constructed responsibility statement
    """

    return MARCSubfield(code="c", value=authors_responsibility_statement)


def _apply_f245_punctuation(subfields: list[MARCSubfield], has_translation: bool) -> None:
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
            elif next_code == "b" and not has_translation:
                value = value + " :"
            elif next_code == "b" and has_translation:
                value = value + " ="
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

def _compact_initial_spaces(in_str: str) -> str:
    # 1. If there are initials with whitespace between them -> remove the whitespace
    # e.g "Von F. C. Schubert" -> "Von F.C. Schubert"
    out = re.sub(r'\b([A-Z])\.\s+(?=[A-Z]\.)', r'\1.', in_str)
    return out

def _clean_responsibility_statement(statement: str) -> str:
    return _compact_initial_spaces(statement)

def assign_f246_variant_title(
    variant_title: str,
    ind1: int = 3,
    ind2: int = 0
) -> MARCDataField:
    """
    Assigns a MARC 246 field for a variant title (e.g., original title in case of translation).

    Args:
        variant_title: The variant title to assign (e.g., original title)
        ind1: Indicator 1 for the 246 field (default is 3 for variant title)
        ind2: Indicator 2 for the 246 field (default is 0)
    Returns:
        MARCDataField: The assigned MARC 246 field for the variant title
    """
    # if the variant title has an article at the beginning, we do not include it in $a
    cleaned_variant_title = strip_initial_article(variant_title)
    subfields = [MARCSubfield(code="a", value=cleaned_variant_title)]
    candidate = MARCFieldCandidate(
        provenance=[],
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(ind1=str(ind1), ind2=str(ind2), subfields=subfields),
    )

    f246_field = MARCDataField(
        MARC_code="246",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return f246_field

def assign_title_fields(
    title: str | None,
    subtitle: str | None,
    authors_responsibility_statement: str | None,
    normalized_title_info: TitleNormalization | None,
    responsible_persons: list[ResponsiblePerson],
    steps_title_normalization: list[Step],
) -> list[MARCDataField]:
    """
    Assigns the MARC 245 (and possibly 246) field for title information based on the extracted bibliography data, including title, subtitle, original title, and responsible persons for the responsibility statement $c.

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
        return []

    steps = []
    fields = []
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
            fields.append(assign_f246_variant_title(normalized_original_title, ind1=3, ind2=1))
    elif normalized_original_title:
        fields.append(assign_f246_variant_title(normalized_original_title, ind1=3, ind2=1))
        b_value = normalized_original_title

    if b_value:
        subfields.append(MARCSubfield(code="b", value=b_value))

    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 245 pro název: '{title}'.",
    )
    steps.extend(steps_title_normalization)
    steps.append(step_assignment)

    if authors_responsibility_statement:
        cleaned_statement = _clean_responsibility_statement(authors_responsibility_statement)
        responsibility_statement_subfield = f245_title_responsibility_statement(
            cleaned_statement
        )
        subfields.append(responsibility_statement_subfield)

    _apply_f245_punctuation(subfields, has_translation=normalized_original_title is not None)

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(ind1=ind1, ind2=ind2, subfields=subfields),
    )

    f245_field = MARCDataField(
        MARC_code="245",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    fields.append(f245_field)

    return fields


if __name__ == "__main__":
    from rich import print
    bib_data = BibliographyRecord(
    title='CATALOGUL REVISTELOR ŞTIINŢIFICE ŞI MEDICALE DIN CLUJ.',
    subtitle=None,
    original_title='CATALOGUE DES REVUES SCIENTIFIQUES ET MÉDICALES DE CLUJ.',
    original_subtitle=None,
    authors=['E. G. Racoviţă', 'A. Valentiny'],
    responsibility_statement='alcătuit sub direcţia lui E. G. Racoviţă ; de către A. Valentiny',
    edition=None,
    edition_responsibility=None,
    series=None,
    volume=None,
    publishing_info=[
        PublishingInfo(
            groups=[
                PublishingGroup(places_of_publishing=['Cluj'], publisher_names=['Universitatea din Cluj'], is_manufacturer=False),
                PublishingGroup(places_of_publishing=['Cluj'], publisher_names=['Tipografia „Corvin“'], is_manufacturer=True)
            ],
            year_of_publishing='1926',
            copyright_date=None
        )
    ],
    translators=[],
    illustrators=[],
    editors=['E. G. Racoviţă'],
    compilers=['A. Valentiny'],
    number_of_pages=455,
    language='rum',
    translated_from=None,
    isbn=None,
    printing_style=None,
    script_system=ScriptSystem.LATIN
)
    responsible_persons = [
        ResponsiblePerson(name="E. G. Racoviţă", lemmatized_name="E. G. Racovita", roles=[Role.AUTHOR, Role.EDITOR]),
        ResponsiblePerson(name="A. Valentiny", lemmatized_name="A. Valentiny", roles=[Role.AUTHOR, Role.COMPILER])
    ]

    steps_title_normalization = [
        Step(
            kind=StepKind.NORMALIZATION,
            description="Normalized title according to rules X, Y, Z."
        )
    ]

    fields = assign_title_fields(
        title=bib_data.title,
        subtitle=bib_data.subtitle,
        authors_responsibility_statement=bib_data.responsibility_statement,
        normalized_title_info=TitleNormalization(
            title="CATALOGUL REVISTELOR ŞTIINŢIFICE ŞI MEDICALE DIN CLUJ.",
            subtitle=None,
            original_title="CATALOGUE DES REVUES SCIENTIFIQUES ET MÉDICALES DE CLUJ.",
            original_subtitle=None
        ),
        responsible_persons=responsible_persons,
        steps_title_normalization=steps_title_normalization

    )
    for field in fields:
        print(field)

