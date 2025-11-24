import logging
from typing import Callable, Optional
from shared.models.domain.bibliography_extraction import BibliographyRecord
from shared.models.marc.fields import (
    MarcField,
    MarcSubfield,
    MarcFieldValue,
    MARCFieldCandidate,
)
from shared.models.workflow.context import WorkflowContext
from shared.models.catalogues.authority import ResponsiblePerson, Role
from shared.models.workflow.provenance import Step, StepKind, Stage
from shared.workflows.helpers.udpipe import is_proper_noun, extract_names_from_string
from shared.workflows.helpers import NameConverter
from shared.utils import _default_normalizer

logger = logging.getLogger(__name__)


def assign_name_roles(
    extracted_bibliography_data: BibliographyRecord,
    normalizer: Callable[[str], str] = _default_normalizer,
    udpipe_service_url: str = "http://localhost:8001",
) -> list[ResponsiblePerson]:
    """
    Assigns roles to names based on the extracted bibliography data.
    args:
        extracted_bibliography_data: The extracted bibliography record
        normalizer: A function to normalize names (default is _default_normalizer)
    """
    role_map = {
        "authors": Role.AUTHOR,
        "compilers": Role.COMPILER,
        "translators": Role.TRANSLATOR,
        "editors": Role.EDITOR,
        "illustrators": Role.ILLUSTRATOR,
        "printers": Role.PRINTER,
        "bibliographic_antecedents": Role.ANTECEDENT,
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

    logger.debug(f"Name-role mapping: {by_name}")

    people: list[ResponsiblePerson] = []
    for name, roles in by_name.items():
        raw_name = NameConverter._strip_honorifics(name)
        lemmatized_names = [raw_name]
        if Role.PRINTER in roles:
            people.append(
                ResponsiblePerson(
                    name=name,
                    lemmatized_name=raw_name,
                    roles=list(roles),
                )
            )
            continue
        try:
            is_name_proper_noun = is_proper_noun(name, udpipe_service_url)
            if not is_name_proper_noun:
                logger.warning(
                    f"Name '{name}' does not appear to be a proper noun. Skipping role assignment."
                )
                continue
        except Exception as e:
            logger.error(f"Error checking if name '{name}' is a proper noun: {e}")
        try:
            lemmatized_names = extract_names_from_string(raw_name, udpipe_service_url)
        except Exception as e:
            logger.error(f"Error lemmatizing name '{name}': {e}")
            lemmatized_names = [raw_name]
        for lemmatized_candidate_name in lemmatized_names:
            logger.info(
                f"raw_name: {name} | Lemmatized name: {lemmatized_candidate_name}"
            )
            people.append(
                ResponsiblePerson(
                    name=name,
                    lemmatized_name=lemmatized_candidate_name,
                    roles=list(roles),
                )
            )
    logger.info(f"Assigned roles to {len(people)} people")
    return people


def add_person_field(
    workflow_ctx: WorkflowContext,
    field_id: str,
    person_name: str,
    lemmatized_name: str,
    roles: list[Role],
    is_main: bool,
    authority_id: str | None = None,
):
    steps = []
    marc_code = "100" if is_main else "700"
    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"Jméno {person_name} extrahováno z fotografií pomocí vLLM. Přiřazení rolí: {', '.join([role.value for role in roles])}.",
    )
    steps.append(step_extraction)

    step_lemmatization = Step(
        kind=StepKind.NORMALIZATION,
        description=f"Lemmatizace jména {person_name} na {lemmatized_name}.",
    )
    steps.append(step_lemmatization)

    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description=f"Přiřazení MARC pole {marc_code} pro osobu {lemmatized_name} s rolemi: {', '.join([role.value for role in roles])}.",
    )
    steps.append(step_assignment)

    inverted_name = (
        NameConverter.to_inverted_form(lemmatized_name) if lemmatized_name else None
    )
    name = person_name or ""
    if inverted_name and Role.PRINTER not in roles:
        name = inverted_name
        step_name_conversion = Step(
            kind=StepKind.NORMALIZATION,
            description=f"Převedení jména {lemmatized_name} na autorskou formu {inverted_name}.",
        )
        steps.append(step_name_conversion)

    subfields = [
        MarcSubfield(
            code="a",
            value=name,
        ),
    ]
    if authority_id:
        subfields.append(MarcSubfield(code="7", value=authority_id))

    for role in roles:
        subfields.append(MarcSubfield(code="4", value=role.value))

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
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


def process_people(workflow_ctx: WorkflowContext) -> WorkflowContext:
    people: list[ResponsiblePerson] = workflow_ctx.responsible_persons
    logger.info(f"Processing {len(people)} people for MARC field assignment")

    direct_creators = [person for person in people if Role.AUTHOR in person.roles]

    if direct_creators:
        first_author = direct_creators[0]
        logger.info(f"Assigning main author (100): {first_author.name}")
        add_person_field(
            workflow_ctx,
            first_author.id,
            first_author.name,
            first_author.lemmatized_name,
            first_author.roles,
            is_main=True,
        )

        logger.info(f"Assigning {len(direct_creators) - 1} additional authors (700)")
        for person in direct_creators[1:]:
            add_person_field(
                workflow_ctx,
                person.id,
                person.name,
                person.lemmatized_name,
                person.roles,
                is_main=False,
            )
    else:
        logger.warning("No authors found in extracted bibliography data")

    other_contributors = [p for p in people if p not in direct_creators]
    if other_contributors:
        logger.info(
            f"Assigning {len(other_contributors)} non-author contributors (700)"
        )
        for person in other_contributors:
            add_person_field(
                workflow_ctx,
                person.id,
                person.name,
                person.lemmatized_name,
                person.roles,
                False,
            )

    return workflow_ctx
