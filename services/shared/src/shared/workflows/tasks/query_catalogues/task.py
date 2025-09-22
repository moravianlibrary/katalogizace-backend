from .query_catalogues_helpers import (
    search_for_existing_records,
    search_for_author,
    extract_author_info,
)
from hatchet_sdk import Context
from datetime import timedelta
from shared.models.pipelineModels import WorkflowContext, MARCFieldCandidate
from shared.models.query_catalogues import AuthorRecord
from shared.models.assign_bib_info import BibliographyRecord
import Levenshtein
from shared.workflows.helpers import NameConverter
from shared.models.disambiguate import AuthorDisambiguationOutput
import logging
from shared.utils import try_and_parse_response
from .prompt import get_author_disambiguation_prompt
import os
from shared.models.pipelineModels import (
    Evidence,
    MarcFieldValue,
    Field,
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
    extracted_bib_data: BibliographyRecord, author_info: list[AuthorRecord]
) -> list[AuthorRecord]:
    candidates: list[AuthorRecord] = []
    if len(author_info) == 0:
        return []

    if extracted_bib_data.year_of_publishing is not None:
        for author_record in author_info:
            levenshtein_sim = compare_levenshtein(
                NameConverter.to_authorized_form(extracted_bib_data.author),
                author_record.authorized_name.a,
            )
            if levenshtein_sim < LEV_MIN:
                continue
            author_record.levenshtein_sim = levenshtein_sim
            birth = author_record.dates.birth
            death = author_record.dates.death
            author_has_dates = birth is not None and death is not None
            if not author_has_dates:
                candidates.append(author_record)
                continue

            publishing_date = int(extracted_bib_data.year_of_publishing)
            if (publishing_date > int(birth) + BIRTH_BUFFER) and (
                publishing_date <= int(death)
            ):
                candidates.append(author_record)
    return candidates


def disambiguate_LLM(
    services,
    candidates_author_info: list[AuthorRecord],
    extracted_bib_data: BibliographyRecord,
) -> AuthorDisambiguationOutput:
    completion = services.llm_api.chat.completions.create(
        model=os.getenv("API_MODEL", "gpt-oss-120b"),
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": get_author_disambiguation_prompt(
                            extracted_bib_data, candidates_author_info
                        ),
                    }
                ],
            }
        ],
        temperature=0.4,
    )
    result = completion.choices[0].message.content
    result_dict = try_and_parse_response(result)
    author_assessments = AuthorDisambiguationOutput.model_validate(result_dict)
    return author_assessments


def make_evidence_for_author(author_record: AuthorRecord) -> Evidence:
    return Evidence(
        label=f"AUT {author_record.record_id.id_001 or ''} — {author_record.authorized_name.a}",
        kind=EvidenceKind.AUTHORITY,
    )


def _subfields_for_100(ar: AuthorRecord) -> list[MarcSubfield]:
    subfields: list[MarcSubfield] = []
    if ar.authorized_name.a:
        subfields.append(MarcSubfield(code="a", value=ar.authorized_name.a))
    if ar.authorized_name.d:
        subfields.append(MarcSubfield(code="d", value=ar.authorized_name.d))
    if ar.record_id and ar.record_id.id_001:
        subfields.append(MarcSubfield(code="7", value=ar.record_id.id_001))
    return subfields


def _candidate_from_author(
    author_record: AuthorRecord,
    match_probability: float,
    levenshtein_name_sim: float,
    steps: list[Step],
    first_indicator: str,
) -> MARCFieldCandidate:
    subfields = _subfields_for_100(author_record)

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


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def query_catalogues(input, ctx: Context) -> WorkflowContext:
        parent_task_output = ctx.task_output(parents[0])
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
            parent_task_output
        )

        extracted_bib_data = workflow_ctx.raw_extracted_bibliography
        extracted_author_name = NameConverter.to_authorized_form(
            extracted_bib_data.author
        )
        existing_records_assessment, raw_book_records = search_for_existing_records(
            extracted_bib_data
        )
        raw_author_records, query = search_for_author(extracted_bib_data)
        author_records = [
            extract_author_info(record_dict) for record_dict in raw_author_records
        ]

        candidates = filter_candidates(extracted_bib_data, author_records)

        step_search = Step(
            kind=StepKind.AUTHORITY_SEARCH,
            agent="vyhledávání v AUT katalogu - Z39.50",
            inputs={
                "query": query,
                "fetched_count": len(raw_author_records),
            },
            evidence=[
                make_evidence_for_author(author_record) for author_record in candidates
            ],
        )
        logger.info(
            f"{input.storage_book_uuid} has {len(candidates)} candidates for author disambiguation"
        )

        author_disambiguation: AuthorDisambiguationOutput = disambiguate_LLM(
            services, candidates, extracted_bib_data
        )

        f100: Field = workflow_ctx.fields.get("100")

        if f100 is None:
            f100 = Field(
                marc_code=100,
                human_description="Hlavní záhlaví - osobní jméno",
                repeatable=False,
                stage=Stage.DRAFT,
                candidates=[],
            )
            workflow_ctx.fields["100"] = f100

        step_extraction = None
        if len(f100.candidates) > 0:
            if len(f100.candidates[0].provenance) > 0:
                step_extraction = f100.candidates[0].provenance[0]

        for assessment in author_disambiguation.record_assessments:
            print(
                f"name: {assessment.author_name} | record_id: {assessment.record_id} |  match_probability: {assessment.match_probability} | reasoning: {assessment.reasoning}"
            )
            if assessment.match_probability <= 0.05:
                continue

            author_record = next(
                (
                    record
                    for record in candidates
                    if (record.record_id.id_001 == assessment.record_id)
                ),
                None,
            )
            if not author_record:
                continue
            print(author_record)

            levenshtein_name_sim = Levenshtein.ratio(
                extracted_author_name,
                author_record.authorized_name.a or "",
            )
            step_match = Step(
                kind=StepKind.AUTHORITY_MATCH,
                agent=os.getenv("API_MODEL", "gpt-oss-120b"),
                inputs={
                    "disambiguation": [
                        {
                            "id": author_record.record_id.id_001,
                            "name": author_record.authorized_name.a,
                            "field_of_activity": author_record.field_of_activity,
                            "dates": author_record.authorized_name.d,
                            "levenshtein": levenshtein_name_sim,
                        }
                    ],
                    "temperature": 0.4,
                },
                outputs={
                    "assessment": {
                        "id": assessment.record_id,
                        "name": assessment.author_name,
                        "match_probability": assessment.match_probability,
                        "reasoning": assessment.reasoning,
                    }
                },
                evidence=[make_evidence_for_author(author_record)],
            )

            steps = [
                step
                for step in [step_extraction, step_search, step_match]
                if step is not None
            ]
            marc_candidate = _candidate_from_author(
                author_record,
                assessment.match_probability,
                levenshtein_name_sim,
                steps,
                assessment.MARC_first_indicator,
            )
            f100.candidates.append(marc_candidate)

        return workflow_ctx

    return query_catalogues
