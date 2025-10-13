from hatchet_sdk import Context
from shared.utils import encode_image, try_and_parse_response
from datetime import timedelta
from rich import print
from shared.models.assign_bib_info import BibliographyRecord
from shared.workflows.services import Services
from shared.models.schemas import BookRecord
from shared.workflows.tasks.query_catalogues.query_catalogues_helpers import (
    search_by_isbn,
)
from .prompt import get_extraction_prompt
import re
from shared.models.pipelineModels import (
    WorkflowContext,
    MarcField,
    MARCFieldCandidate,
    Stage,
    MarcFieldValue,
    Step,
    Person,
    StepKind,
    Evidence,
    EvidenceKind,
    Role,
    MarcSubfield,
    Marc008Field,
)
from shared.workflows.helpers import NameConverter
from typing import Callable, Optional, Any


def add_person_field(
    workflow_ctx: WorkflowContext,
    field_id: str,
    processed_image_names,
    person_name: str,
    roles: list[Role],
    is_main: bool,
    authority_id: str | None = None,
):
    marc_code = "100" if is_main else "700"
    step = Step(
        kind=StepKind.EXTRACTION,
        agent="qwen-ocr-bib-info",
        inputs={"images": processed_image_names},
        evidence=[
            Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
        ],
        outputs={"name": person_name},
    )
    authorized_name = (
        NameConverter.to_authorized_form(person_name) if person_name else None
    )
    subfields = [
        MarcSubfield(
            code="a",
            value=authorized_name or person_name or "",
        ),
    ]
    if authority_id:
        subfields.append(MarcSubfield(code="7", value=authority_id))

    for role in roles:
        subfields.append(MarcSubfield(code="4", value=role.value))

    candidate = MARCFieldCandidate(
        provenance=[step],
        score=0.75,
        marc_representation=MarcFieldValue(ind1=None, ind2=None, subfields=subfields),
    )

    field = MarcField(
        id=field_id,
        marc_code=marc_code,
        repeatable=(marc_code == "700"),
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    workflow_ctx.fields.setdefault(marc_code, []).append(field)


def process_people(
    workflow_ctx: WorkflowContext, processed_image_names: list[str]
) -> WorkflowContext:
    people: list[Person] = workflow_ctx.responsible_persons

    direct_creators = [person for person in people if Role.author in person.roles]

    if direct_creators:
        first_author = direct_creators[0]
        add_person_field(
            workflow_ctx,
            first_author.id,
            processed_image_names,
            first_author.name,
            first_author.roles,
            is_main=True,
        )

        for person in direct_creators[1:]:
            add_person_field(
                workflow_ctx,
                person.id,
                processed_image_names,
                person.name,
                person.roles,
                is_main=False,
            )

    for person in people:
        if person in direct_creators:
            continue

        add_person_field(
            workflow_ctx,
            person.id,
            processed_image_names,
            person.name,
            person.roles,
            False,
        )

    return workflow_ctx


def extract_bib_info(
    services: Services, processed_image_names: list[str], OCR_text: str
) -> BibliographyRecord:
    """
    Extracts bibliography information from OCR text and processed images using an vLLM.

    Args:
        services (Services): The services object containing the LLM API and vision model.
        processed_image_names (list[str]): List of processed image filenames for the book.
        OCR_text (str): The OCR text extracted from the book images.
    Returns:
        BibliographyRecord: The extracted bibliography record.
    """
    images = [
        services.storage.download_image("images", key) for key in processed_image_names
    ]

    base64_images = [encode_image(image) for image in images if image is not None]

    content: list[Any] = [{"type": "text", "text": get_extraction_prompt(OCR_text)}]
    for base64_img in base64_images:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"},
            }
        )

    completion = services.llm_api.chat.completions.create(
        model=services.vision_model,
        messages=[
            {
                "role": "user",
                "content": content,
            },
        ],
        temperature=0.1,
    )
    try:
        response = try_and_parse_response(completion.choices[0].message.content)
    except ValueError as e:
        print(e)
        raise ValueError(f"Failed to parse LLM response: {e}")

    extracted_bibliography_data = BibliographyRecord(**response)
    return extracted_bibliography_data


def _default_normalizer(s: str) -> str:
    s = s.strip()
    s = re.sub(r"\s+", " ", s)
    return s


def assign_name_roles(
    extracted_bibliography_data: BibliographyRecord,
    normalizer: Callable[[str], str] = _default_normalizer,
) -> list[Person]:
    """
    Assigns roles to names based on the extracted bibliography data.
    args:
        extracted_bibliography_data: The extracted bibliography record
        normalizer: A function to normalize names (default is _default_normalizer)
    """
    role_map = {
        "authors": Role.author,
        "compilers": Role.compiler,
        "translators": Role.translator,
        "editors": Role.editor,
        "illustrators": Role.illustrator,
        "printers": Role.printer,
    }

    by_name: dict[str, set[Role]] = {}

    def add_roles(names: Optional[list[str]], role: Role):
        for raw in names or []:
            if not raw:
                continue
            name = normalizer(raw) if isinstance(raw, str) else raw
            if not name:
                continue
            by_name.setdefault(name, set()).add(role)

    for attr, role in role_map.items():
        add_roles(getattr(extracted_bibliography_data, attr, None), role)

    for attr, role in role_map.items():
        add_roles(getattr(extracted_bibliography_data, attr, None), role)
    print(by_name)

    people: list[Person] = []
    for name, roles in by_name.items():
        people.append(Person(name=name, roles=list(roles)))

    return people


def assign_f041_language(
    language: Optional[str],
    translated_from: Optional[str],
    processed_image_names: list[str],
) -> Optional[MarcField]:
    """
    Creates the MARC 041 field for language information. Based on the extracted language data.

    Args:
        language (Optional[str]): The language of the text.
        translated_from (Optional[str]): The original language if the text is a translation.
        processed_image_names (list[str]): List of processed image filenames for the book.
    Returns:
        Optional[MarcField]: The assigned MARC field or None if language is not provided
    """
    if language is None:
        return None

    if translated_from is not None:
        # translated 041
        # ind = 1
        # $a kod jazyka textu
        # $h kod jazyka originalu

        step = Step(
            kind=StepKind.EXTRACTION,
            agent="qwen-ocr-bib-info",
            inputs={"images": processed_image_names},
            evidence=[
                Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
            ],
            outputs={
                "language": language,
                "translated_from": translated_from,
            },
        )
        language_of_text = language.strip().lower()
        translated_from = translated_from.strip().lower()
        field = MarcField(
            marc_code="041",
            repeatable=True,
            stage=Stage.DRAFT,
            candidates=[
                MARCFieldCandidate(
                    score=0.75,  # extraction default
                    provenance=[step],
                    marc_representation=MarcFieldValue(
                        ind1="1",
                        subfields=[
                            MarcSubfield(code="$a", value=language_of_text),
                            MarcSubfield(code="$h", value=translated_from),
                        ],
                    ),
                )
            ],
        )
        return field
    else:
        # 008/35-37 only
        ...


def clean_record(
    services: Services, extracted_bibliography: BibliographyRecord
) -> BibliographyRecord:
    print("##### BEFORE CLEANING ######")
    print(extracted_bibliography.model_dump_json(indent=2))
    prompt = f"""
    Clean up the given bibliography record extracted from book title page so that it can be turned into MARC record later.
    
    rules: 
    - All names (of both people and corporations) should be in nominative. e.g. authors: ["Jindřicha Nováka"] becomes authors: ["Jindřich Novák"]
    - Keep the casing.
    - There should not be any prefixes or roles in front of the names (such as "translated by"). 
    - The places of publishing should be kept as they are.

    return the processed record in the same json format as it is on the input, following this schema, do not include any other text:
    {BibliographyRecord.model_json_schema()}
    
    {extracted_bibliography.model_dump_json(indent=2)}
    """
    completion = services.llm_api.chat.completions.create(
        model="gemini-2.5-flash",
        messages=[
            {"role": "user", "content": [{"type": "text", "text": prompt}]},
        ],
        temperature=0.1,
    )
    try:
        response = try_and_parse_response(completion.choices[0].message.content)
    except ValueError as e:
        print(e)
        raise ValueError(f"Failed to clean record: {e}")

    print(completion)
    extracted_bibliography_data = BibliographyRecord(**response)
    print("##### AFTER CLEANING ######")
    print(extracted_bibliography_data.model_dump_json(indent=2))
    return extracted_bibliography_data


def assign_f264_publisher(
    places_of_publishing: Optional[list[str]],
    publishers: Optional[list[str]],
    year_of_publishing: Optional[int],
    processed_image_names: list[str],
) -> Optional[MarcField]:
    """
    Creates the MARC 264 field for publisher information. Based on the extracted places of publishing, publishers, and year of publishing data.
    Args:
        places_of_publishing: List of places of publishing
        publishers: List of publisher names
        year_of_publishing: Year of publishing
        processed_image_names: List of processed image filenames for the book
    Returns:
        Optional[MarcField]: The assigned MARC field or None if no relevant data is provided
    """
    if not places_of_publishing and not publishers and not year_of_publishing:
        return None

    step = Step(
        kind=StepKind.EXTRACTION,
        agent="qwen-ocr-bib-info",
        inputs={"images": processed_image_names},
        evidence=[
            Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
        ],
        outputs={
            "place_of_publishing": places_of_publishing,
            "publisher": publishers,
            "year_of_publishing": str(year_of_publishing)
            if year_of_publishing
            else None,
        },
    )

    # $a - Place of publication
    subfields = []
    if places_of_publishing:
        for place in places_of_publishing:
            place = place.strip()
            subfields.append(MarcSubfield(code="a", value=place))

    # $b - Publisher name
    if publishers:
        for publisher in publishers:
            publisher = publisher.strip()
            subfields.append(MarcSubfield(code="b", value=publisher))

    # $c - Date of publication
    year = str(year_of_publishing)
    subfields.append(MarcSubfield(code="c", value=year))

    candidate = MARCFieldCandidate(
        provenance=[step],
        score=0.75,
        marc_representation=MarcFieldValue(
            ind1=None,
            ind2="1",
            subfields=subfields,
        ),
    )

    field = MarcField(
        marc_code="264",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field


def assign_f245_title(
    extracted_bib_data: BibliographyRecord,
    processed_image_names: list[str],
    workflow_ctx: WorkflowContext,
) -> Optional[MarcField]:
    if extracted_bib_data.title is None:
        return None

    step = Step(
        kind=StepKind.EXTRACTION,
        agent="qwen-ocr-bib-info",
        inputs={"images": processed_image_names},
        evidence=[
            Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
        ],
        outputs={
            "title": extracted_bib_data.title,
            "subtitle": extracted_bib_data.subtitle,
            "original_title": extracted_bib_data.original_title,
        },
    )

    has_main_entry = any(
        person
        for person in workflow_ctx.responsible_persons
        if Role.author in person.roles
    )
    ind1 = "1" if has_main_entry else "0"

    title = extracted_bib_data.title.strip()
    ind2 = _count_non_filing_characters(title)

    subfields = []

    subfields.append(MarcSubfield(code="a", value=title))

    b_parts = []

    if extracted_bib_data.subtitle and extracted_bib_data.subtitle.strip():
        b_parts.append(extracted_bib_data.subtitle.strip())

    if extracted_bib_data.original_title and extracted_bib_data.original_title.strip():
        b_parts.append(extracted_bib_data.original_title.strip())

    if b_parts:
        b_value = ""
        if extracted_bib_data.subtitle and extracted_bib_data.subtitle.strip():
            b_value = extracted_bib_data.subtitle.strip()
            if (
                extracted_bib_data.original_title
                and extracted_bib_data.original_title.strip()
            ):
                b_value += f" = {extracted_bib_data.original_title.strip()}"
        elif (
            extracted_bib_data.original_title
            and extracted_bib_data.original_title.strip()
        ):
            b_value = extracted_bib_data.original_title.strip()

        if b_value:
            subfields.append(MarcSubfield(code="b", value=b_value))

    responsibility_parts = []

    if extracted_bib_data.authors:
        authors_str = ", ".join(extracted_bib_data.authors)
        responsibility_parts.append(authors_str)

    other_contributors = []
    if extracted_bib_data.editors:
        editors_str = ", ".join(extracted_bib_data.editors)
        other_contributors.append(
            f"editor {editors_str}"
            if len(extracted_bib_data.editors) == 1
            else f"editoři {editors_str}"
        )

    if extracted_bib_data.translators:
        translators_str = ", ".join(extracted_bib_data.translators)
        other_contributors.append(f"překlad {translators_str}")

    if extracted_bib_data.illustrators:
        illustrators_str = ", ".join(extracted_bib_data.illustrators)
        other_contributors.append(f"ilustrace {illustrators_str}")

    if other_contributors:
        responsibility_parts.extend(other_contributors)

    if responsibility_parts:
        responsibility_statement = " ; ".join(responsibility_parts)
        subfields.append(MarcSubfield(code="c", value=responsibility_statement))

    candidate = MARCFieldCandidate(
        provenance=[step],
        score=0.75,
        marc_representation=MarcFieldValue(ind1=ind1, ind2=ind2, subfields=subfields),
    )

    field = MarcField(
        marc_code="245",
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
    edition: Optional[str], processed_image_names: list[str]
) -> Optional[MarcField]:
    """
    Creates the MARC 250 field for edition information. Based on the extracted edition data.
    Args:
        edition: The edition information extracted from the book
        processed_image_names: List of processed image filenames for the book
    Returns:
        Optional[MarcField]: The assigned MARC field or None if edition is not provided
    """
    if edition is None:
        return None

    step = Step(
        kind=StepKind.EXTRACTION,
        agent="qwen-ocr-bib-info",
        inputs={"images": processed_image_names},
        evidence=[
            Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
        ],
        outputs={
            "edition": edition,
        },
    )

    candidate = MARCFieldCandidate(
        provenance=[step],
        score=0.75,
        marc_representation=MarcFieldValue(
            ind1=None,
            ind2=None,
            subfields=[MarcSubfield(code="a", value=edition.strip())],
        ),
    )
    field = MarcField(
        marc_code="250",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field


def assign_f490_series(
    series: Optional[str], volume: Optional[str], processed_image_names: list[str]
) -> Optional[MarcField]:
    """
    Creates the MARC 490 field for series information. Based on the extracted series and volume data.
    Args:
        series: The series name
        volume: The volume information within the series
        processed_image_names: List of processed image filenames for the book
    Returns:
        Optional[MarcField]: The assigned MARC field or None if series is not provided
    """
    if series is None:
        return None

    step = Step(
        kind=StepKind.EXTRACTION,
        agent="qwen-ocr-bib-info",
        inputs={"images": processed_image_names},
        evidence=[
            Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
        ],
        outputs={
            "series": series,
            "volume": volume,
        },
    )

    subfields = [MarcSubfield(code="a", value=series.strip())]
    if volume:
        subfields.append(MarcSubfield(code="v", value=volume.strip()))

    candidate = MARCFieldCandidate(
        provenance=[step],
        score=0.75,
        marc_representation=MarcFieldValue(ind1="0", ind2="0", subfields=subfields),
    )
    field = MarcField(
        marc_code="490",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field


def assign_f020_isbn(
    isbn: Optional[str], processed_image_names: list[str]
) -> Optional[MarcField]:
    """
    Assigns the MARC 020 field (ISBN) based on extracted bibliography data.

    Args:
        isbn: The ISBN number to assign
        processed_image_names: List of processed image filenames for the book

    Returns:
        Optional[MarcField]: The assigned MARC field or None if not applicable
    """
    if isbn is None:
        return None

    if not search_by_isbn(isbn):
        return None
    step = Step(
        kind=StepKind.EXTRACTION,
        agent="qwen-ocr-bib-info",
        inputs={"images": processed_image_names},
        evidence=[
            Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
        ],
        outputs={
            "isbn": isbn,
        },
    )

    candidate = MARCFieldCandidate(
        provenance=[step],
        score=0.75,  # extraction default
        marc_representation=MarcFieldValue(
            ind1=None,
            ind2=None,
            subfields=[MarcSubfield(code="a", value=isbn.strip())],
        ),
    )

    field = MarcField(
        marc_code="020",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )
    return field


def assign_f008_control_field(
    extracted_bib_data: BibliographyRecord, processed_image_names: list[str]
) -> Marc008Field:
    """
    Assigns the MARC 008 control field based on extracted bibliography data.
    Mostly placeholder for now.
    Args:

        extracted_bib_data: The extracted bibliography data
        processed_image_names: List of processed image filenames for the book
    Returns:
        Marc008Field object representing the 008 control field
    """
    step = Step(
        kind=StepKind.EXTRACTION,
        agent="qwen-ocr-bib-info",
        inputs={"images": processed_image_names},
        evidence=[
            Evidence(label="OCR Text + Page Images", kind=EvidenceKind.PAGE_IMAGE)
        ],
        outputs={
            "year_of_publishing": str(extracted_bib_data.year_of_publishing)
            if extracted_bib_data.year_of_publishing
            else None,
            "language": extracted_bib_data.language,
            "places_of_publishing": extracted_bib_data.places_of_publishing,
        },
    )

    language_code = "und"
    if extracted_bib_data.language:
        language_code = extracted_bib_data.language.strip().lower()[:3]

    place_code = "xx"  # TODO

    literary_form = "0"  # TODO

    illustrations = None
    if extracted_bib_data.illustrators:
        illustrations = "a"

    field_008 = Marc008Field(
        date_type="s",
        date1=str(extracted_bib_data.year_of_publishing)
        if extracted_bib_data.year_of_publishing
        else None,
        place_of_publication=place_code,
        illustrations=illustrations,
        target_audience=" ",
        literary_form=literary_form,
        language=language_code,
        provenance=[step],
        stage=Stage.DRAFT,
    )

    return field_008


def assign_fields(workflow_ctx: WorkflowContext, processed_image_names: list[str]):
    """
    Assigns candidates to various MARC fields in the workflow context based on extracted bibliography data.
    Args:
        workflow_ctx: The workflow context object
        processed_image_names: List of processed image filenames for the book
    Returns:
        None (modifies workflow_ctx in place)
    """
    workflow_ctx = process_people(workflow_ctx, processed_image_names)
    extracted_bibliography_data = workflow_ctx.raw_extracted_bibliography

    f008 = assign_f008_control_field(extracted_bibliography_data, processed_image_names)
    workflow_ctx.field_008 = f008

    f020 = assign_f020_isbn(extracted_bibliography_data.isbn, processed_image_names)
    if f020 is not None:
        workflow_ctx.fields.setdefault("020", []).append(f020)

    f041 = assign_f041_language(
        extracted_bibliography_data.language,
        extracted_bibliography_data.translated_from,
        processed_image_names,
    )
    if f041 is not None:
        workflow_ctx.fields.setdefault("041", []).append(f041)

    f245 = assign_f245_title(
        extracted_bibliography_data, processed_image_names, workflow_ctx
    )
    if f245 is not None:
        workflow_ctx.fields.setdefault("245", []).append(f245)

    f250 = assign_f250_edition(
        extracted_bibliography_data.edition, processed_image_names
    )
    if f250 is not None:
        workflow_ctx.fields.setdefault("250", []).append(f250)

    f264 = assign_f264_publisher(
        extracted_bibliography_data.publishers,
        extracted_bibliography_data.places_of_publishing,
        extracted_bibliography_data.year_of_publishing,
        processed_image_names,
    )
    if f264 is not None:
        workflow_ctx.fields.setdefault("264", []).append(f264)

    f490 = assign_f490_series(
        extracted_bibliography_data.series,
        extracted_bibliography_data.volume,
        processed_image_names,
    )
    if f490 is not None:
        workflow_ctx.fields.setdefault("490", []).append(f490)


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def assign_bib_info(input: BookRecord, ctx: Context) -> WorkflowContext:
        """
        Task for extracting and assigning bibliographic information from OCR text and book images

        Args:
            input (BookRecord): The book record containing book ID and image references.
            ctx (Context): The Hatchet task context.
        Returns:
            WorkflowContext: The updated workflow context object with extracted bibliographic information.
        """
        if parents and len(parents) > 0:
            ocr_task_output = ctx.task_output(parents[0])
        else:
            raise ValueError("Parent task is required for assign_bib_info")
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(ocr_task_output)
        processed_image_names = services.storage.list_book_images(
            "images", input.id, "processed"
        )

        extracted_bibliography_data = extract_bib_info(
            services, processed_image_names, workflow_ctx.raw_ocr_text
        )
        extracted_bibliography_data = clean_record(
            services, extracted_bibliography_data
        )
        workflow_ctx.raw_extracted_bibliography = extracted_bibliography_data
        workflow_ctx.responsible_persons = assign_name_roles(
            extracted_bibliography_data
        )

        assign_fields(workflow_ctx, processed_image_names)

        return workflow_ctx

    return assign_bib_info
