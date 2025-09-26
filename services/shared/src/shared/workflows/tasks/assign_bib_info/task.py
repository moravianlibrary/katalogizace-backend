from hatchet_sdk import Context
from shared.utils import encode_image, try_and_parse_response
from datetime import timedelta
from rich import print
from shared.models.assign_bib_info import AssignBibInfoOutput, BibliographyRecord
from shared.workflows.services import Services
from .prompt import prompt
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
)
from shared.workflows.helpers import NameConverter
from typing import Callable, Optional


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
    subfields = [
        MarcSubfield(
            code="a",
            value=NameConverter.to_authorized_form(person_name),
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
    services: Services, processed_image_names: list[str]
) -> BibliographyRecord:
    images = [
        services.storage.download_image("images", key) for key in processed_image_names
    ]

    base64_images = [encode_image(image) for image in images]

    completion = services.llm.chat.completions.create(
        model="qwen/qwen2.5-vl-7b",
        messages=[
            {
                "role": "user",
                "content": [{"type": "text", "text": prompt}]
                + [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"},
                    }
                    for base64_img in base64_images
                ],
            },
        ],
        temperature=0.1,
    )
    try:
        response = try_and_parse_response(completion.choices[0].message.content)
    except ValueError as e:
        print(e)
        return AssignBibInfoOutput(status=f"failed, {e}")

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
        people.append(Person(name=name, roles=roles))

    return people


def assign_f041_language(
    extracted_bib_data: BibliographyRecord, processed_image_names: list[str]
) -> Optional[MarcField]:
    if extracted_bib_data.language is None:
        return None

    if extracted_bib_data.translated_from is not None:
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
                "language": extracted_bib_data.language,
                "translated_from": extracted_bib_data.translated_from,
            },
        )
        language_of_text = extracted_bib_data.language.strip().lower()
        translated_from = extracted_bib_data.translated_from.strip().lower()
        field = MarcField(
            marc_code="041",
            repeatable=True,
            stage=Stage.DRAFT,
            candidates=[
                MARCFieldCandidate(
                    score="0.75",  # extraction default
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


def assign_f264_publisher(
    extracted_bib_data: BibliographyRecord, processed_image_names: list[str]
) -> Optional[MarcField]: ...  # TODO


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def assign_bib_info(input, ctx: Context) -> WorkflowContext:
        ocr_task_output = ctx.task_output(parents[0])
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(ocr_task_output)
        processed_image_names = services.storage.list_book_images(
            "images", input.storage_book_uuid, "processed"
        )

        extracted_bibliography_data = extract_bib_info(services, processed_image_names)
        workflow_ctx.raw_extracted_bibliography = extracted_bibliography_data
        workflow_ctx.responsible_persons = assign_name_roles(
            extracted_bibliography_data
        )

        workflow_ctx = process_people(workflow_ctx, processed_image_names)

        f041 = assign_f041_language(extracted_bibliography_data, processed_image_names)
        if f041 is not None:
            workflow_ctx.fields.setdefault("041", []).append(f041)
        return workflow_ctx

    return assign_bib_info
