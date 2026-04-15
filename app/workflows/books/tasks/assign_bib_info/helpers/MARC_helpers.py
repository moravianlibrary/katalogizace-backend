from app.schemas.workflow.image import PageType
import math
from app.core.settings import LibrarySettings
from app.services.book_service import BookService
import logging
from typing import Optional
from app.repositories.city_marc_repository import CityMARCRepository
from app.schemas.domain.bibliography_extraction import BibliographyRecord, PrintingStyle
from app.schemas.MARC.fields import (
    MARCDataField,
    MARCControlField,
    MARCSubfield,
    MARC008Field,
    MARCFieldValue,
    MARCFieldCandidate,
)
from datetime import datetime
from app.schemas.workflow.context import WorkflowContext
from app.schemas.catalogues.authority import ResponsiblePerson, Role
from app.schemas.workflow.provenance import Step, StepKind, Stage
from app.workflows.helpers.udpipe import normalize_publishing_place_udpipe
from .llm_helpers import normalize_publishing_place_llm
from app.workflows.books.tasks.assign_bib_info.helpers.people_fields import (
    process_people,
)
from PyZ3950 import zoom
from app.schemas.workflow.physical_description import PhysicalDescription
from app.workflows.books.tasks.query_catalogues.query_records_caslin import (
    validate_isbn,
)
from .field_008 import assign_country_code

from app.schemas.protocols import LLMClient
from app.workflows.books.tasks.assign_bib_info.helpers.llm_helpers import (
    normalize_publisher_name_llm,
    normalize_series_name_llm,
    normalize_title_llm,
)

from app.workflows.helpers.udpipe import normalize_name_udpipe

logger = logging.getLogger(__name__)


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


def create_isbn_field(
    isbn: str,
) -> MARCDataField:
    """
    Creates MARC 020 field for a VALID ISBN.
    Args:
        isbn: The extracted ISBN
    Returns:
        MARCDataField object representing the 020 field with the ISBN
    """
    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"ISBN '{isbn}' extrahováno z fotografií pomocí vLLM.",
    )
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 020 pro ISBN '{isbn}'.",
    )
    steps = [step_extraction, step_assignment]

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=[MARCSubfield(code="a", value=isbn.strip())],
        ),
    )

    return MARCDataField(
        MARC_code="020",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )


def assign_f020_isbn(
    connection: zoom.Connection,
    isbn: Optional[str],
) -> Optional[MARCDataField]:
    """
    Assigns the MARC 020 field for ISBN information. It first validates the extracted ISBN by searching the catalog, if valid, creates the MARCDataField for it.

    Args:
        connection: The Z39.50 connection to the catalog for validating the ISBN
        isbn: The extracted ISBN to validate and assign
    Returns:
        Optional[MARCDataField]: The assigned MARC 020 field if the ISBN is valid, otherwise None

    """
    if isbn is None:
        logger.debug("No ISBN found in extracted data")
        return None

    logger.info(f"Validating ISBN: {isbn}")

    if not validate_isbn(connection, isbn):
        logger.warning(f"ISBN validation failed for: {isbn}")
        return None

    logger.info(f"ISBN validated successfully: {isbn}")

    return create_isbn_field(isbn)


async def assign_f008_control_field(
    extracted_bib_data: BibliographyRecord,
    city_marc_repository: CityMARCRepository,
    udpipe_service_url: str,
    llm_client: LLMClient,
    llm_model: str,
) -> MARC008Field:
    """
    Creates the MARC 008 control field based on extracted bibliographic data.
    Args:
        extracted_bib_data: The extracted bibliographic data
        city_marc_repository: Repository for looking up country codes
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
    if (
        extracted_bib_data.places_of_publishing
        and extracted_bib_data.places_of_publishing[0]
    ):
        normalized_place = extracted_bib_data.places_of_publishing[0].strip()
        normalized_place = normalize_publishing_place_udpipe(
            normalized_place, service_url=udpipe_service_url
        )
        if not normalized_place:
            normalized_place = normalize_publishing_place_llm(
                extracted_bib_data.places_of_publishing[0],
                llm_client,
                llm_model,
            )
        place_code = await assign_country_code(city_marc_repository, normalized_place)

    literary_form = "0"  # TODO

    illustrations = None
    if extracted_bib_data.illustrators:
        illustrations = "a"

    field_008 = MARC008Field(
        date_type="s",
        date_entered=datetime.now().strftime("%y%m%d"),
        date1=str(extracted_bib_data.year_of_publishing)
        if extracted_bib_data.year_of_publishing
        else None,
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


def assign_f041_language(
    language: Optional[str],
    translated_from: Optional[str],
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

    if translated_from is not None:
        # translated 041
        # ind = 1
        # $a kod jazyka textu
        # $h kod jazyka originalu

        step_extraction = Step(
            kind=StepKind.EXTRACTION,
            description=f"Jazyk textu '{language}' a původní jazyk '{translated_from}' extrahovány z fotografií pomocí vLLM.",
        )
        step_assignment = Step(
            kind=StepKind.ASSIGNMENT,
            description=f"Přiřazení MARC pole 041 pro jazyk textu '{language}' a původní jazyk '{translated_from}'.",
        )

        language_of_text = language.strip().lower()
        translated_from = translated_from.strip().lower()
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
                            MARCSubfield(code="h", value=translated_from),
                        ],
                    ),
                )
            ],
        )
        return field
    else:
        # 008/35-37 only
        ...


async def assign_f044_country_code(
    city_marc_repository: CityMARCRepository,
    places_of_publishing: Optional[list[str]],
    udpipe_service_url: str,
    llm_client: LLMClient,
    llm_model: str,
) -> Optional[MARCDataField]:
    """
    Creates the MARC 044 field for country code based on place of publishing.
    Args:
        city_marc_repository: Repository for looking up country codes
        places_of_publishing: The place of publishing extracted from the book
    Returns:
        MARCDataField object representing the 044 field
    """
    if not places_of_publishing:
        return None

    country_codes = set()
    for place in places_of_publishing:
        normalized_name = normalize_publishing_place_udpipe(
            place, service_url=udpipe_service_url
        )
        if not normalized_name:
            normalized_name = normalize_publishing_place_llm(
                place, llm_client, llm_model
            )

        country_code = await assign_country_code(city_marc_repository, normalized_name)
        if country_code.strip():
            country_codes.add(country_code)

    if (
        not country_codes or len(country_codes) == 1
    ):  # MARC 044 is only for multiple countries, it will be in 008 15-17 otherwise
        return None

    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"Kódy zemí '{', '.join(country_codes)}' extrahovány z míst vydání '{', '.join(places_of_publishing)}' pomocí vyhledávání v databázi měst.",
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
    normalized_title: str | None,
    normalized_subtitle: str | None,
    normalized_original_title: str | None,
    responsible_persons: list[ResponsiblePerson],
    steps_title_normalization: list[Step],
) -> Optional[MARCDataField]:
    """
    Assigns the MARC 245 field for title information based on the extracted bibliography data, including title, subtitle, original title, and responsible persons for the responsibility statement $c.

    Args:
        extracted_bib_data: The extracted bibliography data containing title information
        normalized_title: The normalized main title, if available
        normalized_subtitle: The normalized subtitle, if available
        normalized_original_title: The normalized original title, if available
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
    if normalized_title:
        title = normalized_title

    subtitle = subtitle
    if subtitle and normalized_subtitle:
        subtitle = normalized_subtitle

    has_main_entry = any(
        person for person in responsible_persons if Role.AUTHOR in person.roles
    )
    ind1 = "1" if has_main_entry else "0"

    ind2 = _count_non_filing_characters(title)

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
        description=f"Přiřazení MARC pole 245 pro název: '{normalized_title}'.",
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


def _count_non_filing_characters(title: str) -> str:
    """Count non-filing characters at the beginning of title for MARC 245 second indicator.

    Args:
        title: The main title string

    Returns:
        String representation of number of characters to skip for filing
    """
    title = title.strip()
    if not title:
        return "0"

    # Common articles
    common_articles = [
        "the ",
        "a ",
        "an ",
        "der ",
        "die ",
        "das ",
        "le ",
        "la ",
        "les ",
        "un ",
        "une ",
    ]

    title_lower = title.lower()

    for article in common_articles:
        if title_lower.startswith(article):
            return str(len(article))

    # Check for contractions like "l'" in French
    if len(title) >= 2 and title_lower[1] == "'":
        return "2"

    return "0"


def assign_f250_edition(
    edition: Optional[str],
) -> Optional[MARCDataField]:
    """
    Creates the MARC 250 field for edition information. Based on the extracted edition data.
    Args:
        edition: The edition information extracted from the book
        processed_image_names: List of processed image filenames for the book
    Returns:
        Optional[MARCDataField]: The assigned MARC field or None if edition is not provided
    """
    if edition is None:
        return None

    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"Vydání '{edition}' extrahováno z fotografií pomocí vLLM.",
    )
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole 250 pro vydání '{edition}'.",
    )
    steps = [step_extraction, step_assignment]

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=[MARCSubfield(code="a", value=edition.strip())],
        ),
    )
    field = MARCDataField(
        MARC_code="250",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field


def f264_publisher_steps(
    places_of_publishing: Optional[list[str]],
    publishers: Optional[list[str]],
    normalized_publishers: Optional[list[str]],
    year_of_publishing: Optional[int],
) -> list[Step]:
    """
    A helper function to create provenance steps for assigning the MARC 264 field based on the extracted publishing information.

    Args:
        places_of_publishing: List of places of publishing
        publishers: List of publisher names
        normalized_publishers: List of normalized publisher names
        year_of_publishing: Year of publishing

    Returns:
        List of Step objects representing the provenance of the 264 field assignment
    """
    steps = []
    step_extraction_description = ""
    step_assignment_description = "Přiřazení MARC pole 264 pro"
    if places_of_publishing:
        step_extraction_description += (
            f"Místa vydání '{', '.join(places_of_publishing)}'"
        )
        step_assignment_description += (
            f" místo vydání '{', '.join(places_of_publishing)}'"
        )
    if publishers:
        step_extraction_description += f", vydavatelé '{', '.join(publishers)}'"
    if year_of_publishing:
        step_extraction_description += f" a rok vydání '{year_of_publishing}'"
        step_assignment_description += f" rok vydání '{year_of_publishing}'"

    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=step_extraction_description.lstrip(", ")
        + " extrahovány z fotografií pomocí vLLM.",
    )

    steps.append(step_extraction)
    if (
        publishers
        and normalized_publishers
        and len(normalized_publishers) == len(publishers)
    ):
        normalization_descriptions = ""
        for original, normalized in zip(publishers, normalized_publishers):
            if original != normalized:
                normalization_descriptions += (
                    f"Normalizace názvu vydavatele '{original}' na '{normalized}'. "
                )
            step_assignment_description += f", vydavatel '{normalized}'"

        if normalization_descriptions:
            step_normalization = Step(
                kind=StepKind.NORMALIZATION,
                description=normalization_descriptions,
            )
            steps.append(step_normalization)

    step_extraction = Step(
        kind=StepKind.ASSIGNMENT,
        description=step_assignment_description + ".",
    )
    steps.append(step_extraction)
    return steps


def assign_f264_publisher(
    places_of_publishing: Optional[list[str]],
    publishers: Optional[list[str]],
    year_of_publishing: Optional[int],
    udpipe_service_url: str,
    llm_client=None,
    text_model: Optional[str] = None,
) -> Optional[MARCDataField]:
    """
    Creates the MARC 264 field for publisher information. Based on the extracted places of publishing, publishers, and year of publishing data.
    Args:
        places_of_publishing: List of places of publishing
        publishers: List of publisher names
        year_of_publishing: Year of publishing
        processed_image_names: List of processed image filenames for the book
    Returns:
        Optional[MARCDataField]: The assigned MARC field or None if no relevant data is provided
    """
    if not places_of_publishing and not publishers and not year_of_publishing:
        return None

    # $a - Place of publication
    subfields = []
    if places_of_publishing:
        for i, place in enumerate(places_of_publishing):
            place_value = place.strip()
            if i < len(places_of_publishing) - 1:
                place_value += " ;"
            else:
                place_value += " :"
            subfields.append(MARCSubfield(code="a", value=place_value))

    # $b - Publisher name
    normalized_publishers = []
    if publishers:
        for publisher in publishers:
            publisher = publisher.strip()
            if llm_client and text_model:
                publisher_normalized = normalize_publisher_name_llm(
                    publisher, llm_client, text_model
                )
            else:
                publisher_normalized = normalize_name_udpipe(
                    publisher, udpipe_service_url
                )

            normalized_publishers.append(publisher_normalized)
            if publisher != publisher_normalized:
                logger.info(
                    f"Normalized publisher name from '{publisher}' to '{publisher_normalized}'"
                )
            publisher_normalized += ","
            subfields.append(MARCSubfield(code="b", value=publisher_normalized))

    steps = f264_publisher_steps(
        places_of_publishing, publishers, normalized_publishers, year_of_publishing
    )
    # $c - Date of publication
    if year_of_publishing:
        year = str(year_of_publishing)
        subfields.append(MARCSubfield(code="c", value=year))

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2="1",
            subfields=subfields,
        ),
    )

    field = MARCDataField(
        MARC_code="264",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field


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
    page_types: list[PageType],
    illustrated: bool,
    book_service: BookService,
    book_id: int,
) -> MARCDataField | None:
    """
    Assigns the MARC 300 field for physical description based on the extracted physical description data. It also adds warnings to the book if certain information cannot be determined.

    Args:
        physical_description: The extracted physical description data for the book
        page_types: The list of page types. Can be used to assign $e - doprovodny material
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
    if physical_description.pagination_type and physical_description.last_page_number:
        step_extraction = Step(
            kind=StepKind.EXTRACTION,
            description=f"Fyzický popis: počet stran '{physical_description.last_page_number}', číslování: {physical_description.pagination_type}, extrahován z fotografií pomocí vLLM.",
        )

        step_assignment = Step(
            kind=StepKind.ASSIGNMENT,
            description=f"Přiřazení MARC pole 300 pro fyzický popis ' počet stran: {physical_description.last_page_number}'.",
        )
        steps = [step_extraction, step_assignment]
        subfield_a = MARCSubfield(
            code="a", value=f"{physical_description.last_page_number} stran"
        )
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

    has_map = PageType.MAP in page_types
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


def f490_series_steps(
    series: str, series_normalized_name: Optional[str], volume: Optional[str]
) -> list[Step]:
    """
    Creates the steps for assigning the MARC 490 field for series information.
    Args:
        series: The series name
        series_normalized_name: The normalized series name
        volume: The volume information within the series
    Returns:
        A list of steps for assigning the MARC 490 field.
    """
    steps = []
    step_extraction_description = f"Informace o edici {series}"

    if volume:
        step_extraction_description += f" a svazku '{volume}'"
    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=step_extraction_description
        + " extrahovány z fotografií pomocí vLLM.",
    )
    steps.append(step_extraction)
    if series and series_normalized_name and series != series_normalized_name:
        step_normalization = Step(
            kind=StepKind.NORMALIZATION,
            description=f"Normalizace názvu edice '{series}' na '{series_normalized_name}'.",
        )
        series = series_normalized_name
        steps.append(step_normalization)

    step_assignment_description = f"Přiřazení MARC pole 490 pro edici {series}"
    if volume:
        step_assignment_description += f" a svazek '{volume}'"
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=step_assignment_description + ".",
    )
    steps.append(step_assignment)
    return steps


def assign_f490_series(
    series: Optional[str], volume: Optional[str], llm_client: LLMClient, text_model: str
) -> Optional[MARCDataField]:
    """
    Creates the MARC 490 field for series information. Based on the extracted series and volume data.
    Args:
        series: The series name
        volume: The volume information within the series
        llm_client: The LLM client for normalization
        text_model: The text model to use for normalization
    Returns:
        Optional[MARCDataField]: The assigned MARC field or None if series is not provided
    """
    if series is None:
        return None

    series_normalized = normalize_series_name_llm(series, llm_client, text_model)

    steps = f490_series_steps(series, series_normalized, volume)
    if series_normalized and series != series_normalized:
        logger.info(f"Normalized series name from '{series}' to '{series_normalized}'")
        series = series_normalized

    subfields = [MARCSubfield(code="a", value=series.strip())]
    if volume:
        subfields[0].value += " ;"
        subfields.append(MARCSubfield(code="v", value=volume.strip()))

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(ind1="0", ind2="0", subfields=subfields),
    )
    field = MARCDataField(
        MARC_code="490",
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


def is_role_present(responsible_persons: list[ResponsiblePerson], role: Role) -> bool:
    for person in responsible_persons:
        if role in person.roles:
            return True
    return False


def normalize_title(
    workflow_ctx: WorkflowContext,
    llm_client: LLMClient,
    text_model: str,
) -> list[Step]:
    steps = []
    raw = workflow_ctx.raw_extracted_bibliography
    if not raw.title:
        return steps
    result = normalize_title_llm(
        raw.title.strip(),
        raw.subtitle.strip() if raw.subtitle else None,
        llm_client,
        text_model,
        raw.language if raw.language else "cs",
    )
    normalized_title = result.normalized_title
    normalized_subtitle = result.normalized_subtitle
    if normalized_title != raw.title:
        steps.append(
            Step(
                kind=StepKind.NORMALIZATION,
                description=f"Normalizace názvu '{raw.title}' na '{normalized_title}'.",
            )
        )
    workflow_ctx.normalized_title = normalized_title
    if raw.subtitle:
        if normalized_subtitle != raw.subtitle:
            steps.append(
                Step(
                    kind=StepKind.NORMALIZATION,
                    description=f"Normalizace podnázvu '{raw.subtitle}' na '{normalized_subtitle}'.",
                )
            )
        workflow_ctx.normalized_subtitle = normalized_subtitle
    return steps


async def assign_fields(
    workflow_ctx: WorkflowContext,
    city_marc_repository: CityMARCRepository,
    SKC_connection,
    library_config: LibrarySettings,
    text_model: str,
    llm_client: LLMClient,
    book_service: BookService,
    udpipe_service_url: str = "http://localhost:8001",
):
    """
    Assigns candidates to various MARC fields in the workflow context based on extracted bibliography data.
    Args:
        workflow_ctx: The workflow context object
        processed_image_names: List of processed image filenames for the book
    Returns:
        None (modifies workflow_ctx in place)
    """
    logger.info("Starting MARC field assignment")

    process_people(workflow_ctx)
    steps_title_normalization = normalize_title(workflow_ctx, llm_client, text_model)
    extracted_bibliography_data = workflow_ctx.raw_extracted_bibliography
    f003 = assign_f003_control_number_identifier(library_config.MARC_organization_code)
    if f003 is not None:
        workflow_ctx.control_fields.setdefault("003", []).append(f003)

    f005 = assign_f005_current_date_time()
    if f005 is not None:
        workflow_ctx.control_fields.setdefault("005", []).append(f005)
    f008 = await assign_f008_control_field(
        extracted_bibliography_data,
        city_marc_repository,
        udpipe_service_url,
        llm_client,
        text_model,
    )
    if f008 is not None:
        f008_rendered = f008.build_008_string()
        f008_field = MARCControlField(
            MARC_code="008",
            stage=Stage.DRAFT,
            value=f008_rendered,
        )
        workflow_ctx.control_fields.setdefault("008", []).append(f008_field)

    f020 = assign_f020_isbn(SKC_connection, extracted_bibliography_data.isbn)
    if f020 is not None:
        workflow_ctx.data_fields.setdefault("020", []).append(f020)

    f040 = assign_f040_cataloging_source(library_config.sigla)
    if f040 is not None:
        workflow_ctx.data_fields.setdefault("040", []).append(f040)

    f041 = assign_f041_language(
        extracted_bibliography_data.language,
        extracted_bibliography_data.translated_from,
    )
    if f041 is not None:
        workflow_ctx.data_fields.setdefault("041", []).append(f041)

    if len(extracted_bibliography_data.places_of_publishing or []) > 1:
        f044 = await assign_f044_country_code(
            city_marc_repository,
            extracted_bibliography_data.places_of_publishing,
            udpipe_service_url,
            llm_client,
            text_model,
        )

        if f044 is not None:
            workflow_ctx.data_fields.setdefault("044", []).append(f044)

    f245 = assign_f245_title(
        extracted_bibliography_data.title,
        extracted_bibliography_data.subtitle,
        extracted_bibliography_data.responsibility_statement,
        workflow_ctx.normalized_title,
        workflow_ctx.normalized_subtitle,
        workflow_ctx.normalized_original_title,
        workflow_ctx.responsible_persons,
        steps_title_normalization,
    )
    if f245 is not None:
        workflow_ctx.data_fields.setdefault("245", []).append(f245)

    f250 = assign_f250_edition(extracted_bibliography_data.edition)
    if f250 is not None:
        workflow_ctx.data_fields.setdefault("250", []).append(f250)

    f264 = assign_f264_publisher(
        extracted_bibliography_data.places_of_publishing,
        extracted_bibliography_data.publishers,
        extracted_bibliography_data.year_of_publishing,
        udpipe_service_url,
        llm_client,
        text_model,
    )
    if f264 is not None:
        workflow_ctx.data_fields.setdefault("264", []).append(f264)

    illustrated = is_role_present(workflow_ctx.responsible_persons, Role.ILLUSTRATOR)
    page_types = [image.page_type for image in workflow_ctx.images if image.page_type is not None]
    if workflow_ctx.physical_description is not None:
        f300 = await assign_f300_physical_description(
            workflow_ctx.physical_description,
            page_types,
            illustrated,
            book_service,
            workflow_ctx.book_id,
        )
        if f300 is not None:
            workflow_ctx.data_fields.setdefault("300", []).append(f300)
    else:
        await book_service.add_book_warning(
            workflow_ctx.book_id,
            "Fyzický popis (pole 300): počet stran a velikost nebylo možné určit.",
        )

    f336 = assign_f336_content_type()
    workflow_ctx.data_fields.setdefault("336", []).append(f336)

    f337 = assign_f337_media_type()
    workflow_ctx.data_fields.setdefault("337", []).append(f337)

    f338 = assign_f338_carrier_type()
    workflow_ctx.data_fields.setdefault("338", []).append(f338)

    f490 = assign_f490_series(
        extracted_bibliography_data.series,
        extracted_bibliography_data.volume,
        llm_client,
        text_model,
    )
    if f490 is not None:
        workflow_ctx.data_fields.setdefault("490", []).append(f490)

    f546 = assign_546_language_note_retro(extracted_bibliography_data.printing_style)
    if f546 is not None:
        workflow_ctx.data_fields.setdefault("546", []).append(f546)

    assigned_fields = [k for k, v in workflow_ctx.data_fields.items() if v]
    logger.info(
        f"MARC field assignment complete. Assigned fields: {', '.join(assigned_fields)}"
    )
