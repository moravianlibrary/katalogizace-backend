from hatchet_sdk import Context
from datetime import timedelta
from shared.models.workflow.context import WorkflowContext
from shared.models.marc.fields import (
    MarcField,
    MARCFieldCandidate,
    FeatureValue,
    MarcFieldValue,
    MarcSubfield,
)
from shared.models.workflow.provenance import Step, StepKind
from shared.models.catalogues.authority import PersonRecord, ResponsiblePerson
from shared.models.catalogues.authority import Role
from shared.models.catalogues.disambiguate import (
    PersonDisambiguationOutput,
    PersonDisambiguationRecordOutput,
)
from shared.models.domain.bibliography_extraction import BibliographyRecord
import Levenshtein
from shared.models.catalogues.viaf import ViafPersonRecord
from shared.models.workflow.state import TaskState
from shared.workflows.helpers import NameConverter
from .query_catalogues_helpers import extract_person_info
from .query_person_viaf import search_viaf_for_person
import logging
from shared.utils import try_and_parse_response
from .prompt import get_person_disambiguation_prompt
from .query_catalogues_helpers import (
    search_for_existing_records,
    search_aut_by_id,
    search_for_person_AUT,
)
from shared.workflows.services import Services
from typing import Optional

LEV_MIN = 0.65
BIRTH_BUFFER = 10

logger = logging.getLogger(__name__)


def compare_levenshtein(extracted_name: str, authority_name: str):
    return Levenshtein.ratio(extracted_name, authority_name)


def process_people(
    workflow_ctx: WorkflowContext,
    services: Services,
):
    logger.info("Starting person authority lookup and disambiguation")

    def find_field_by_person_id(field: MarcField, person_id):
        return field.id == person_id

    extracted_bib_data = workflow_ctx.raw_extracted_bibliography
    people: list[ResponsiblePerson] = workflow_ctx.responsible_persons
    logger.info(f"Processing {len(people)} people for authority lookup")

    direct_creators = [person for person in people if Role.AUTHOR in person.roles]
    logger.info(f"Found {len(direct_creators)} direct creators (authors)")

    with services.get_aut_connection() as aut_conn:
        f700_fields: list[MarcField] = workflow_ctx.fields.get("700", [])
        if direct_creators:
            first_author = direct_creators[0]
            logger.info(f"Processing main author (100 field): {first_author.name}")

            f100_field: MarcField = workflow_ctx.fields.get("100", [])[0]
            if not f100_field:
                logger.warning(
                    f"No 100 field found for first author {first_author.name}"
                )
                return
            extracted_candidate_steps = []
            extracted_candidate = list(
                filter(lambda candidate: candidate.is_extracted, f100_field.candidates)
            )
            if extracted_candidate:
                extracted_candidate_steps = extracted_candidate[0].provenance
            add_person_candidates(
                aut_conn,
                services,
                extracted_bib_data,
                first_author.name,
                f100_field,
                first_author.roles,
                extracted_candidate_steps,
            )

            if len(direct_creators) > 1:
                logger.info(
                    f"Processing {len(direct_creators) - 1} additional authors (700 fields)"
                )
            for person in direct_creators[1:]:
                person_field_list = list(
                    filter(
                        lambda field: find_field_by_person_id(field, person.id),
                        f700_fields,
                    )
                )
                if person_field_list:
                    person_field = person_field_list[0]
                    extracted_candidate_steps = []
                    extracted_candidate = list(
                        filter(
                            lambda candidate: candidate.is_extracted,
                            person_field.candidates,
                        )
                    )
                    if extracted_candidate:
                        extracted_candidate_steps = extracted_candidate[0].provenance
                    logger.debug(f"Processing additional author: {person.name}")
                    add_person_candidates(
                        aut_conn,
                        services,
                        extracted_bib_data,
                        person.name,
                        person_field,
                        person.roles,
                        extracted_candidate_steps,
                    )
                else:
                    logger.warning(f"No 700 field found for author: {person.name}")

        other_contributors = [p for p in people if p not in direct_creators]
        if other_contributors:
            logger.info(f"Processing {len(other_contributors)} non-author contributors")
            for person in other_contributors:
                person_field_list = list(
                    filter(
                        lambda field: find_field_by_person_id(field, person.id),
                        f700_fields,
                    )
                )
                if person_field_list:
                    person_field = person_field_list[0]
                    logger.debug(
                        f"Processing contributor: {person.name} (roles: {person.roles})"
                    )
                    add_person_candidates(
                        aut_conn,
                        services,
                        extracted_bib_data,
                        person.name,
                        person_field,
                        person.roles,
                    )
                else:
                    logger.warning(f"No 700 field found for contributor: {person.name}")

    logger.info("Completed person authority lookup and disambiguation")


def filter_viaf_records(
    person_name_raw: str,
    authorized_person_name: str,
    viaf_person_records: list[ViafPersonRecord],
) -> list[ViafPersonRecord]:
    logger.info(
        f"Filtering {len(viaf_person_records)} VIAF records for '{authorized_person_name}' "
        f"(raw: '{person_name_raw}'), threshold: {LEV_MIN}"
    )

    passed = []
    for record in viaf_person_records:
        if record.name_field.a is not None:
            raw_sim = Levenshtein.ratio(
                person_name_raw.lower(), record.name_field.a.lower()
            )
            authorized_sim = Levenshtein.ratio(
                authorized_person_name.lower(), record.name_field.a.lower()
            )
            logger.debug(
                f"VIAF {record.viaf_record_id} | {record.name_field.a} | "
                f"raw_sim: {raw_sim:.3f} | auth_sim: {authorized_sim:.3f}"
            )
            if (raw_sim >= LEV_MIN) or (authorized_sim >= LEV_MIN):
                passed.append(record)
                logger.debug("✓ Passed similarity threshold")
            else:
                logger.debug("✗ Below similarity threshold")
        else:
            logger.debug(
                f"VIAF {record.viaf_record_id} | No authorized name, including by default"
            )
            passed.append(record)

    logger.info(f"Filtered to {len(passed)} VIAF records after Levenshtein check")
    return passed


def search_viaf(name_raw: str, authorized_name: str) -> list[ViafPersonRecord]:
    viaf_records: list[ViafPersonRecord] = []
    viaf_ids = set()
    for name_form in [name_raw, authorized_name]:
        logger.debug(f"Searching VIAF for name: '{name_form}'")
        viaf_person_records, query = search_viaf_for_person(name_form)
        # 2. vyfiltrujeme podle Levenshteina
        viaf_person_records_filtered = filter_viaf_records(
            name_raw, authorized_name, viaf_person_records
        )
        for record in viaf_person_records_filtered:
            if record.viaf_record_id not in viaf_ids:
                viaf_ids.add(record.viaf_record_id)
                viaf_records.append(record)
        logger.info(
            f"Found {len(viaf_person_records)} existing VIAF records for name form: '{name_form}'"
        )

    return viaf_records


def add_person_candidates(
    aut_connection,
    services,
    extracted_bib_data: BibliographyRecord,
    person_name_raw: str,
    field: MarcField,
    roles: list[Role],
    steps_so_far: list[Step] = [],
):
    """
    Workflow:
    1. Prohledame VIAF podle jmena (raw a autorizovaneho)
    2. Ziskame VIAF zaznamy, vyfiltrujeme podle Levenshteina
    3. Pro kazdy VIAF zaznam, ktery ma NKC ID, ziskame AUT zaznam # TODO nezahazovat zaznamy bez NKC, prohledat jine katalogy
    4. Prohledame AUT podle jmena (raw a autorizovaneho)
    5. Spojime vsechny kandidaty z VIAF a AUT, vyfiltrujeme podle Levenshteina a datumu
    6. LLM call pro disambiguaci kandidatu
    """
    logger.info(
        f"Looking up authority candidates for: {person_name_raw} (roles: {[r.value for r in roles]})"
    )

    authorized_person_name = NameConverter.to_authorized_form(person_name_raw)

    # 1. Prohledavame VIAF podle jmena (raw a autorizovaneho), 2. vyfiltrujeme podle Levenshteina
    viaf_person_records = search_viaf(person_name_raw, authorized_person_name)
    step_viaf = Step(
        kind=StepKind.AUTHORITY_SEARCH,
        description=f"Vyhledávání ve VIAF pro jmenné varianty: {person_name_raw} a {authorized_person_name}. Nalezeno {len(viaf_person_records)} záznamů.",
    )

    logger.debug(f"Authorized form: {authorized_person_name}")

    candidates: list[PersonRecord] = []

    # Process VIAF records and fetch AUT records
    # 3. Pro kazdy VIAF zaznam, ktery ma NKC ID, ziskame AUT zaznam
    logger.info(f"Fetching AUT records for {len(viaf_person_records)} VIAF matches")
    for viaf_record in viaf_person_records:
        logger.debug(
            f"Processing VIAF record {viaf_record.viaf_record_id}: {viaf_record.authority_ids}"
        )

        if viaf_record.authority_ids.get("NKC", None) is None:
            logger.debug(f"VIAF {viaf_record.viaf_record_id}: No NKC ID, skipping")
            continue

        nkc_id = viaf_record.authority_ids["NKC"]
        logger.debug(f"Searching AUT by NKC ID: {nkc_id}")
        person_record_raw = search_aut_by_id(aut_connection, nkc_id)

        if person_record_raw is None:
            logger.warning(f"No AUT record found for NKC ID: {nkc_id}")
            continue

        person_record = extract_person_info(person_record_raw, "AUT")
        person_record.viaf_record_id = viaf_record.viaf_record_id
        person_record.authority_ids = viaf_record.authority_ids
        candidates.append(person_record)
        logger.debug(
            f"Added AUT candidate: {person_record.record_id} - {person_record.name_field.a}"
        )

    step_viaf_aut = Step(
        kind=StepKind.AUTHORITY_SEARCH,
        description=f"Vyhledávání v AUT podle NKC ID získaných z VIAF. Nalezeno {len(candidates)} záznamů.",
    )

    # 4. Prohledame AUT primo podle jmena (raw a autorizovaneho)
    logger.info(f"Searching AUT directly for: {authorized_person_name}")
    aut_candidates_raw, aut_query = search_for_person_AUT(
        aut_connection, person_name_raw, or_surname=False
    )
    aut_candidates_auth, _ = search_for_person_AUT(
        aut_connection, authorized_person_name, or_surname=False
    )
    logger.info(f"Direct AUT search returned {len(aut_candidates_raw)} records")

    aut_candidates = [extract_person_info(raw, "AUT") for raw in aut_candidates_raw] + [
        extract_person_info(raw, "AUT") for raw in aut_candidates_auth
    ]
    viaf_candidate_ids = [c.record_id for c in candidates if c.record_id is not None]

    step_aut = Step(
        kind=StepKind.AUTHORITY_SEARCH,
        description=f"Vyhledávání v AUT pro jmenné varianty: {person_name_raw} a {authorized_person_name}. Nalezeno {len(aut_candidates)} záznamů.",
    )

    added_count = 0
    for aut_record in aut_candidates:
        if aut_record.record_id in viaf_candidate_ids:
            logger.debug(
                f"AUT {aut_record.record_id} already in candidates from VIAF, skipping"
            )
            continue
        candidates.append(aut_record)
        added_count += 1
        logger.debug(
            f"Added unique AUT candidate: {aut_record.record_id} - {aut_record.name_field.a}"
        )

    if added_count > 0:
        logger.info(f"Added {added_count} unique AUT candidates not found via VIAF")

    logger.info(f"Total candidates before filtering: {len(candidates)}")
    candidate_records = filter_candidates(
        authorized_person_name, extracted_bib_data.year_of_publishing, candidates
    )
    logger.info(
        f"Filtered to {len(candidate_records)} candidates after date/name check"
    )

    logger.info(
        f"{len(candidate_records)} candidates for {authorized_person_name} person disambiguation"
    )

    if len(candidate_records) == 0:
        logger.info(
            f"No candidates found for {person_name_raw}, skipping disambiguation"
        )
        return

    logger.info(f"Starting LLM disambiguation for {len(candidate_records)} candidates")
    person_disambiguation_result: PersonDisambiguationOutput = disambiguate_LLM(
        services, candidate_records, extracted_bib_data, roles
    )

    step_disambiguation = Step(
        kind=StepKind.DISAMBIGUATION,
        description=f"Přiřazení pravděpodobností shody pro {len(person_disambiguation_result.record_assessments)} kandidátů pomocí LLM.",
    )

    logger.info(
        f"LLM disambiguation complete. Creating MARC candidates for {len(person_disambiguation_result.record_assessments)} assessments"
    )
    steps = steps_so_far + [step_viaf, step_viaf_aut, step_aut, step_disambiguation]
    person_candidates = create_marc_person_candidates(
        candidate_records,
        person_disambiguation_result.record_assessments,
        authorized_person_name,
        steps,
        roles,
    )

    logger.info(
        f"Added {len(person_candidates)} MARC person candidates to field {field.marc_code}"
    )
    field.candidates.extend(person_candidates)


def filter_candidates(
    extracted_name_aut_form: str,
    year_of_publishing: Optional[int],
    person_info: list[PersonRecord],
) -> list[PersonRecord]:
    logger.debug(
        f"Filtering {len(person_info)} candidates by Levenshtein (min: {LEV_MIN}) "
        f"and dates (year: {year_of_publishing}, buffer: {BIRTH_BUFFER} years)"
    )

    candidates: list[PersonRecord] = []
    if len(person_info) == 0:
        return []

    filtered_by_name = 0
    filtered_by_date = 0
    passed = 0

    for person_record in person_info:
        if person_record.name_field.a is None:
            logger.debug(f"Record {person_record.record_id}: No name field, skipping")
            continue

        levenshtein_sim = compare_levenshtein(
            extracted_name_aut_form,
            person_record.name_field.a,
        )

        if levenshtein_sim < LEV_MIN:
            filtered_by_name += 1
            logger.debug(
                f"Record {person_record.record_id}: Levenshtein {levenshtein_sim:.3f} < {LEV_MIN}, filtered"
            )
            continue

        person_record.levenshtein_sim = levenshtein_sim

        birth_str = person_record.dates.birth
        death_str = person_record.dates.death

        if birth_str is None or death_str is None:
            logger.debug(
                f"Record {person_record.record_id}: Missing dates (birth: {birth_str}, death: {death_str}), including"
            )
            candidates.append(person_record)
            passed += 1
            continue

        if year_of_publishing is None:
            logger.debug(
                f"Record {person_record.record_id}: No publishing year to check, including"
            )
            candidates.append(person_record)
            passed += 1
            continue

        try:
            birth = int(birth_str)
            death = int(death_str)
            publishing_date = int(year_of_publishing)

            if (publishing_date > birth + BIRTH_BUFFER) and (publishing_date <= death):
                logger.debug(
                    f"Record {person_record.record_id}: Date check passed "
                    f"({birth + BIRTH_BUFFER} < {publishing_date} <= {death})"
                )
                candidates.append(person_record)
                passed += 1
            else:
                filtered_by_date += 1
                logger.debug(
                    f"Record {person_record.record_id}: Date check failed "
                    f"({birth + BIRTH_BUFFER} < {publishing_date} <= {death})"
                )
        except (ValueError, TypeError) as e:
            logger.warning(
                f"Record {person_record.record_id}: Error parsing dates: {e}, including anyway"
            )
            candidates.append(person_record)
            passed += 1

    logger.info(
        f"Filtering results: {passed} passed, {filtered_by_name} filtered by name, "
        f"{filtered_by_date} filtered by date"
    )
    return candidates


def disambiguate_LLM(
    services,
    candidates_person_info: list[PersonRecord],
    extracted_bib_data: BibliographyRecord,
    roles: list[Role],
) -> PersonDisambiguationOutput:
    logger.info(
        f"Calling LLM for person disambiguation with {len(candidates_person_info)} candidates, "
        f"model: {services.text_model}"
    )

    try:
        completion = services.llm_api.chat.completions.create(
            model=services.text_model,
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
        logger.info(
            f"LLM disambiguation call successful. Tokens used: "
            f"{getattr(completion.usage, 'total_tokens', 'unknown')}"
        )
    except Exception as e:
        logger.error(f"LLM disambiguation call failed: {e}", exc_info=True)
        raise

    result = completion.choices[0].message.content

    try:
        result_dict = try_and_parse_response(result)
        person_assessments = PersonDisambiguationOutput.model_validate(result_dict)
        logger.info(
            f"Successfully parsed {len(person_assessments.record_assessments)} disambiguation assessments"
        )
        logger.debug(f"Assessments: {person_assessments}")
        return person_assessments
    except Exception as e:
        logger.error(f"Failed to parse LLM disambiguation response: {e}", exc_info=True)
        logger.debug(f"Raw LLM response: {result}")
        raise


def _subfields_for_100(ar: PersonRecord, roles: list[Role]) -> list[MarcSubfield]:
    subfields: list[MarcSubfield] = []
    if ar.name_field.a:
        subfields.append(MarcSubfield(code="a", value=ar.name_field.a))
    if ar.name_field.d:
        subfields.append(MarcSubfield(code="d", value=ar.name_field.d))
    if ar.record_id:
        subfields.append(MarcSubfield(code="7", value=ar.record_id))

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
    steps_search: list[Step],
    roles: list[Role],
) -> list[MARCFieldCandidate]:
    logger.debug(
        f"Creating MARC candidates from {len(record_assessments)} assessments "
        f"for {extracted_person_name}"
    )

    candidates: list[MARCFieldCandidate] = []
    low_probability_count = 0
    missing_record_count = 0

    for assessment in record_assessments:
        if assessment.match_probability <= 0.05:
            low_probability_count += 1
            logger.debug(
                f"Assessment for {assessment.record_id}: match_probability {assessment.match_probability:.3f} <= 0.05, skipping"
            )
            continue

        person_record = next(
            (
                record
                for record in person_candidates
                if (record.record_id == assessment.record_id)
            ),
            None,
        )
        if not person_record:
            missing_record_count += 1
            logger.warning(
                f"Assessment for {assessment.record_id}: Record not found in candidates, skipping"
            )
            continue

        levenshtein_name_sim = Levenshtein.ratio(
            extracted_person_name,
            person_record.name_field.a or "",
        )

        logger.debug(
            f"Creating MARC candidate for {assessment.record_id} ({assessment.person_name}): "
            f"match_probability={assessment.match_probability:.3f}, "
            f"levenshtein={levenshtein_name_sim:.3f}, "
            f"combined_score={(assessment.match_probability + levenshtein_name_sim) / 2:.3f}"
        )

        steps = steps_search + []
        marc_candidate = _candidate_from_person(
            person_record,
            assessment.match_probability,
            levenshtein_name_sim,
            steps,
            assessment.MARC_first_indicator,
            roles,
        )
        candidates.append(marc_candidate)

    logger.info(
        f"Created {len(candidates)} MARC candidates. Skipped: {low_probability_count} (low probability), "
        f"{missing_record_count} (missing record)"
    )
    return candidates


def register(workflow, services: Services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    async def query_catalogues(input, ctx: Context) -> WorkflowContext:
        logger.info(f"Starting query_catalogues task for book: {input.book_id}")

        if not parents or len(parents) == 0:
            logger.error("No parent task provided for query_catalogues")
            await services.db_service.update_book_state(
                input.book_id,
                TaskState.FAILED,
                "Query catalogues task requires a parent task",
            )
            raise ValueError("Parent task is required for query_catalogues")

        try:
            parent_task_output = ctx.task_output(parents[0])
            logger.debug(f"Retrieved output from parent task: {parents[0]}")
            workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
                parent_task_output
            )
            logger.debug("Successfully validated workflow context from parent task")
        except Exception as e:
            await services.db_service.update_book_state(
                input.book_id,
                TaskState.FAILED,
                "Failed to validate workflow context from parent task",
            )
            logger.error(f"Failed to validate workflow context: {e}", exc_info=True)
            raise

        extracted_bib_data = workflow_ctx.raw_extracted_bibliography
        logger.info(
            f"Searching for existing records: title='{extracted_bib_data.title}', "
            f"authors={extracted_bib_data.authors}, year={extracted_bib_data.year_of_publishing}, "
            f"isbn={extracted_bib_data.isbn}"
        )

        try:
            with services.get_skc_connection() as skc_conn:
                existing_records = search_for_existing_records(
                    skc_conn,
                    extracted_bib_data.title,
                    extracted_bib_data.authors,
                    extracted_bib_data.year_of_publishing,
                    extracted_bib_data.isbn,
                )
                if existing_records:
                    await services.db_service.upload_existing_records(
                        input.book_id, existing_records
                    )
                logger.info(
                    f"Found {len(existing_records) if existing_records else 0} existing book records"
                )
        except Exception as e:
            logger.error(f"Failed to search for existing records: {e}", exc_info=True)

        try:
            process_people(workflow_ctx, services)
            logger.info(
                f"Successfully completed query_catalogues task for book: {input.book_id}"
            )
        except Exception as e:
            await services.db_service.update_book_state(
                input.book_id,
                TaskState.FAILED,
                f"Failed to complete query_catalogues task: {str(e)}",
            )

            logger.error(
                f"Failed to complete query_catalogues task for book {input.book_id}: {e}",
                exc_info=True,
            )
            raise

        return workflow_ctx

    return query_catalogues
