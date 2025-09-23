from hatchet_sdk import Context
from datetime import timedelta
from shared.models.pipelineModels import WorkflowContext, MARCFieldCandidate
from shared.models.query_catalogues import PersonRecord
from shared.models.disambiguate import (
    PersonDisambiguationOutput,
    PersonDisambiguationRecordOutput,
)
from shared.models.assign_bib_info import BibliographyRecord
import Levenshtein
from shared.workflows.helpers import NameConverter
from .query_catalogues_helpers import search_for_person, extract_person_info
import logging
from shared.utils import try_and_parse_response
from .prompt import get_person_disambiguation_prompt
from .query_catalogues_helpers import search_for_existing_records
from shared.workflows.services import Services
import os
from typing import Optional
from shared.models.pipelineModels import (
    Evidence,
    Person,
    Role,
    MarcFieldValue,
    MarcField,
    Step,
    FeatureValue,
    StepKind,
    Stage,
    MarcSubfield,
    EvidenceKind,
)
from rich import print

LEV_MIN = 0.60
BIRTH_BUFFER = 10

logger = logging.getLogger(__name__)


def compare_levenshtein(extracted_name: str, authority_name: str):
    return Levenshtein.ratio(extracted_name, authority_name)


def filter_candidates(
    extracted_name_aut_form: str,
    year_of_publishing: Optional[int],
    person_info: list[PersonRecord],
) -> list[PersonRecord]:
    candidates: list[PersonRecord] = []
    if len(person_info) == 0:
        return []

    for person_record in person_info:
        levenshtein_sim = compare_levenshtein(
            extracted_name_aut_form,
            person_record.authorized_name.a,
        )
        if levenshtein_sim < LEV_MIN:
            continue
        person_record.levenshtein_sim = levenshtein_sim
        birth = person_record.dates.birth
        death = person_record.dates.death
        person_has_dates = birth is not None and death is not None
        if not person_has_dates or year_of_publishing:
            candidates.append(person_record)
            continue

        publishing_date = int(year_of_publishing)
        if (publishing_date > int(birth) + BIRTH_BUFFER) and (
            publishing_date <= int(death)
        ):
            candidates.append(person_record)
    return candidates


def disambiguate_LLM(
    services,
    candidates_person_info: list[PersonRecord],
    extracted_bib_data: BibliographyRecord,
    roles: list[Role],
) -> PersonDisambiguationOutput:
    completion = services.llm_api.chat.completions.create(
        model=os.getenv("API_MODEL", "gpt-oss-120b"),
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": get_person_disambiguation_prompt(
                            extracted_bib_data, candidates_person_info, roles
                        ),
                    }
                ],
            }
        ],
        temperature=0.4,
    )
    result = completion.choices[0].message.content
    result_dict = try_and_parse_response(result)
    person_assessments = PersonDisambiguationOutput.model_validate(result_dict)
    print(person_assessments)
    return person_assessments


def make_evidence_for_person(person_record: PersonRecord) -> Evidence:
    return Evidence(
        label=f"AUT {person_record.record_id.id_001 or ''} — {person_record.authorized_name.a}",
        kind=EvidenceKind.AUTHORITY,
    )


def _subfields_for_100(ar: PersonRecord, roles: list[Role]) -> list[MarcSubfield]:
    subfields: list[MarcSubfield] = []
    if ar.authorized_name.a:
        subfields.append(MarcSubfield(code="a", value=ar.authorized_name.a))
    if ar.authorized_name.d:
        subfields.append(MarcSubfield(code="d", value=ar.authorized_name.d))
    if ar.record_id and ar.record_id.id_001:
        subfields.append(MarcSubfield(code="7", value=ar.record_id.id_001))

    for role in roles:
        subfields.append(MarcSubfield(code="4", value=role.value))
    return subfields


def _candidate_from_person(
    person_record: PersonRecord,
    match_probability: float,
    levenshtein_name_sim: float,
    steps: list[Step],
    first_indicator: str,
    roles: list[Role],
) -> MARCFieldCandidate:
    subfields = _subfields_for_100(person_record, roles)

    ind1 = ""
    if first_indicator is not None:
        ind1 = first_indicator
    return MARCFieldCandidate(
        marc_representation=MarcFieldValue(ind1=ind1, ind2="", subfields=subfields),
        scoring_features={
            "levenshtein_name": FeatureValue(value=levenshtein_name_sim),
            "disambiguation_score": FeatureValue(value=match_probability),
        },
        provenance=steps,
        score=float(match_probability + levenshtein_name_sim) / 2,
    )


def create_marc_person_candidates(
    person_candidates: list[PersonRecord],
    record_assessments: list[PersonDisambiguationRecordOutput],
    extracted_person_name: str,
    step_search: Step,
    roles: list[Role],
) -> MARCFieldCandidate:
    candidates = []
    for assessment in record_assessments:
        if assessment.match_probability <= 0.05:
            continue

        person_record = next(
            (
                record
                for record in person_candidates
                if (record.record_id.id_001 == assessment.record_id)
            ),
            None,
        )
        if not person_record:
            continue

        levenshtein_name_sim = Levenshtein.ratio(
            extracted_person_name,
            person_record.authorized_name.a or "",
        )
        step_match = Step(
            kind=StepKind.AUTHORITY_MATCH,
            agent=os.getenv("API_MODEL", "gpt-oss-120b"),
            inputs={
                "disambiguation": [
                    {
                        "id": person_record.record_id.id_001,
                        "name": person_record.authorized_name.a,
                        "field_of_activity": person_record.field_of_activity,
                        "bio": person_record.notes_bio,
                        "dates": person_record.authorized_name.d,
                        "levenshtein": levenshtein_name_sim,
                    }
                ],
                "temperature": 0.4,
            },
            outputs={
                "assessment": {
                    "id": assessment.record_id,
                    "name": assessment.person_name,
                    "match_probability": assessment.match_probability,
                    "reasoning": assessment.reasoning,
                }
            },
            evidence=[make_evidence_for_person(person_record)],
        )

        steps = [step for step in [step_search, step_match] if step is not None]
        marc_candidate = _candidate_from_person(
            person_record,
            assessment.match_probability,
            levenshtein_name_sim,
            steps,
            assessment.MARC_first_indicator,
            roles,
        )
        candidates.append(marc_candidate)
    return candidates


def process_people(
    workflow_ctx: WorkflowContext,
    services: Services,
):
    def find_field_by_person_id(field: MarcField, person_id):
        return field.id == person_id

    extracted_bib_data = workflow_ctx.raw_extracted_bibliography
    people: list[Person] = workflow_ctx.responsible_persons

    direct_creators = [person for person in people if Role.author in person.roles]

    f700_fields: list[MarcField] = workflow_ctx.fields.get("700")
    if direct_creators:
        first_author = direct_creators[0]

        f100_field: list[MarcField] = workflow_ctx.fields.get("100")[0]
        add_person_candidates(
            services,
            extracted_bib_data,
            first_author.name,
            f100_field,
            first_author.roles,
        )
        for person in direct_creators[1:]:
            person_field_list = list(
                filter(
                    lambda field: find_field_by_person_id(field, person.id), f700_fields
                )
            )
            if person_field_list:
                person_field = person_field_list[0]
                add_person_candidates(
                    services,
                    extracted_bib_data,
                    person.name,
                    person_field,
                    person.roles,
                )

    for person in people:
        if person in direct_creators:
            continue

        person_field_list = list(
            filter(lambda field: find_field_by_person_id(field, person.id), f700_fields)
        )
        if person_field_list:
            person_field = person_field_list[0]
            add_person_candidates(
                services, extracted_bib_data, person.name, person_field, person.roles
            )


def add_person_candidates(
    services,
    extracted_bib_data: BibliographyRecord,
    person_name_raw: str,
    field: MarcField,
    roles: list[Role],
):
    authorized_person_name = NameConverter.to_authorized_form(person_name_raw)
    raw_person_records, query = search_for_person(person_name_raw)
    person_records = [
        extract_person_info(record_dict) for record_dict in raw_person_records
    ]
    candidate_records = filter_candidates(
        authorized_person_name, extracted_bib_data.year_of_publishing, person_records
    )
    step_search = Step(
        kind=StepKind.AUTHORITY_SEARCH,
        agent="vyhledávání v AUT katalogu - Z39.50",
        inputs={
            "query": query,
            "fetched_count": len(raw_person_records),
        },
        evidence=[
            make_evidence_for_person(person_record)
            for person_record in candidate_records
        ],
    )
    logger.info(
        f"{len(candidate_records)} candidates for {authorized_person_name} person disambiguation"
    )

    person_disambiguation_result: PersonDisambiguationOutput = disambiguate_LLM(
        services, candidate_records, extracted_bib_data, roles
    )
    person_candidates = create_marc_person_candidates(
        candidate_records,
        person_disambiguation_result.record_assessments,
        authorized_person_name,
        step_search,
        roles,
    )
    field.candidates.extend(person_candidates)


def process_person(
    workflow_ctx: WorkflowContext, services: Services
) -> WorkflowContext:
    extracted_bib_data = workflow_ctx.raw_extracted_bibliography

    for i in range(len(extracted_bib_data.authors)):
        author_name = extracted_bib_data.authors[i]
        extracted_author_name = NameConverter.to_authorized_form(author_name)

        raw_person_records, query = search_for_person(author_name)
        person_records = [
            extract_person_info(record_dict) for record_dict in raw_person_records
        ]

        candidates = filter_candidates(
            extracted_author_name, extracted_bib_data.year_of_publishing, person_records
        )
        step_search = Step(
            kind=StepKind.AUTHORITY_SEARCH,
            agent="vyhledávání v AUT katalogu - Z39.50",
            inputs={
                "query": query,
                "fetched_count": len(raw_person_records),
            },
            evidence=[
                make_evidence_for_person(person_record) for person_record in candidates
            ],
        )
        logger.info(
            f"{len(candidates)} candidates for {extracted_author_name} author disambiguation"
        )

        person_disambiguation: PersonDisambiguationOutput = disambiguate_LLM(
            services, candidates, extracted_bib_data
        )

        if i == 0:
            author_fields: list[MarcField] = workflow_ctx.fields.get("100")

            if author_fields is None:
                author_field = MarcField(
                    marc_code="100",
                    repeatable=False,
                    stage=Stage.DRAFT,
                    candidates=[],
                )
                workflow_ctx.fields["100"] = [author_field]

            f100 = workflow_ctx.fields.get("100")[0]
            author_candidates = create_marc_person_candidates(
                candidates,
                person_disambiguation.record_assessments,
                extracted_author_name,
                step_search,
            )
            f100.candidates.extend(author_candidates)
        else:
            f700_fields: list[MarcField] = workflow_ctx.fields.get("700")

            if f700_fields is None:
                author_field = MarcField(
                    marc_code=700,
                    repeatable=True,
                    stage=Stage.DRAFT,
                    candidates=[],
                )
                workflow_ctx.fields["700"] = [author_field]

            if len(f700_fields) >= i:
                f_700 = f700_fields[i - 1]
                author_candidates = create_marc_person_candidates(
                    candidates,
                    person_disambiguation.record_assessments,
                    extracted_author_name,
                    step_search,
                )
                f_700.candidates.extend(author_candidates)
    return workflow_ctx


def register(workflow, services: Services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def query_catalogues(input, ctx: Context) -> WorkflowContext:
        parent_task_output = ctx.task_output(parents[0])
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
            parent_task_output
        )
        existing_records_assessment, raw_book_records = search_for_existing_records(
            workflow_ctx.raw_extracted_bibliography
        )
        process_people(workflow_ctx, services)

        return workflow_ctx

    return query_catalogues
