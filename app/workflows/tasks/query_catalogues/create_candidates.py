from app.schemas.workflow.context import WorkflowContext
from app.schemas.MARC.fields import (
    MARCDataField,
    MARCFieldCandidate,
    FeatureValue,
    MARCFieldValue,
    MARCSubfield,
)
from app.schemas.workflow.provenance import Step, StepKind
from app.schemas.catalogues.authority import PersonRecord, ResponsiblePerson
from app.schemas.catalogues.authority import Role
from app.workflows.workflow_services import WorkflowServices
from app.schemas.catalogues.disambiguate import (
    PersonDisambiguationRecordOutput,
)
from app.schemas.domain.bibliography_extraction import BibliographyRecord
import Levenshtein
from app.schemas.catalogues.viaf import ViafPersonRecord
from app.workflows.helpers import NameConverter
from .extract_person_info import extract_person_info
from .query_person_viaf import search_viaf_for_person
import logging
from .query_AUT import (
    search_aut_by_id,
    search_for_person_AUT,
)
from .query_anakon import search_for_person_AUT_anakon
from typing import Optional
from .disambiguate import disambiguate_LLM
from app.utils import compare_levenshtein

LEV_MIN = 0.65
BIRTH_BUFFER = 10

logger = logging.getLogger(__name__)


async def process_people(
    workflow_ctx: WorkflowContext,
    services: WorkflowServices,
):
    logger.info("Starting person authority lookup and disambiguation")

    def find_field_by_person_id(field: MARCDataField, person_id):
        return field.id == person_id

    extracted_bib_data = workflow_ctx.raw_extracted_bibliography
    people: list[ResponsiblePerson] = workflow_ctx.responsible_persons
    logger.info(f"Processing {len(people)} people for authority lookup")

    direct_creators = [person for person in people if Role.AUTHOR in person.roles]
    logger.info(f"Found {len(direct_creators)} direct creators (authors)")

    def process_with_aut_connection():
        with services.get_aut_connection() as aut_conn:
            f700_fields: list[MARCDataField] = workflow_ctx.fields.get("700", [])
            if direct_creators:
                first_author = direct_creators[0]
                logger.info(f"Processing main author (100 field): {first_author.name}")

                f100_field: MARCDataField = workflow_ctx.fields.get("100", [])[0]
                if not f100_field:
                    logger.warning(
                        f"No 100 field found for first author {first_author.name}"
                    )
                    return
                extracted_candidate_steps = []
                extracted_candidate = list(
                    filter(
                        lambda candidate: candidate.is_extracted, f100_field.candidates
                    )
                )
                if extracted_candidate:
                    extracted_candidate_steps = extracted_candidate[0].provenance
                add_person_candidates(
                    aut_conn,
                    services,
                    extracted_bib_data,
                    first_author.lemmatized_name,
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
                            extracted_candidate_steps = extracted_candidate[
                                0
                            ].provenance
                        logger.debug(f"Processing additional author: {person.name}")
                        add_person_candidates(
                            aut_conn,
                            services,
                            extracted_bib_data,
                            person.lemmatized_name,
                            person_field,
                            person.roles,
                            extracted_candidate_steps,
                        )
                    else:
                        logger.warning(f"No 700 field found for author: {person.name}")

            other_contributors = [p for p in people if p not in direct_creators]
            if other_contributors:
                logger.info(
                    f"Processing {len(other_contributors)} non-author contributors"
                )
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
                            person.lemmatized_name,
                            person_field,
                            person.roles,
                        )
                    else:
                        logger.warning(
                            f"No 700 field found for contributor: {person.name}"
                        )

    # Wrap the entire AUT connection operation with retry logic
    await services.with_z3950_retry(
        process_with_aut_connection,
        max_retries=3,
        operation_name="Process people with AUT connection",
    )

    logger.info("Completed person authority lookup and disambiguation")


def filter_viaf_records(
    person_name_raw: str,
    inverted_person_name: str,
    viaf_person_records: list[ViafPersonRecord],
) -> list[ViafPersonRecord]:
    logger.info(
        f"Filtering {len(viaf_person_records)} VIAF records for '{inverted_person_name}' "
        f"(raw: '{person_name_raw}'), threshold: {LEV_MIN}"
    )

    passed = []
    for record in viaf_person_records:
        if record.name_field.a is not None:
            raw_sim = Levenshtein.ratio(
                person_name_raw.lower(), record.name_field.a.lower()
            )
            inverted_sim = Levenshtein.ratio(
                inverted_person_name.lower(), record.name_field.a.lower()
            )
            logger.debug(
                f"VIAF {record.viaf_record_id} | {record.name_field.a} | "
                f"raw_sim: {raw_sim:.3f} | auth_sim: {inverted_sim:.3f}"
            )
            if (raw_sim >= LEV_MIN) or (inverted_sim >= LEV_MIN):
                passed.append(record)
                logger.debug("✓ Passed similarity threshold")
            else:
                logger.debug("✗ Below similarity threshold")
        else:
            logger.debug(
                f"VIAF {record.viaf_record_id} | No inverted name, including by default"
            )
            passed.append(record)

    logger.info(f"Filtered to {len(passed)} VIAF records after Levenshtein check")
    return passed


def search_viaf(name_raw: str, inverted_name: str) -> list[ViafPersonRecord]:
    viaf_records: list[ViafPersonRecord] = []
    viaf_ids = set()
    for name_form in [name_raw, inverted_name]:
        logger.debug(f"Searching VIAF for name: '{name_form}'")
        viaf_person_records, query = search_viaf_for_person(name_form)
        # 2. vyfiltrujeme podle Levenshteina
        viaf_person_records_filtered = filter_viaf_records(
            name_raw, inverted_name, viaf_person_records
        )
        for record in viaf_person_records_filtered:
            if record.viaf_record_id not in viaf_ids:
                viaf_ids.add(record.viaf_record_id)
                viaf_records.append(record)
        logger.info(
            f"Found {len(viaf_person_records)} existing VIAF records for name form: '{name_form}'"
        )

    return viaf_records


def search_viaf_candidates(person_name_raw: str, inverted_person_name: str):
    """
    Search VIAF for both raw and inverted name forms.
    Returns VIAF records and provenance step.
    """
    viaf_records = search_viaf(person_name_raw, inverted_person_name)
    step = Step(
        kind=StepKind.AUTHORITY_SEARCH,
        description=f"Vyhledávání ve VIAF pro jmenné varianty: {person_name_raw} a {inverted_person_name}. Nalezeno {len(viaf_records)} záznamů.",
    )
    return viaf_records, step


def fetch_aut_from_viaf_records(
    aut_connection_generator, viaf_records: list[ViafPersonRecord]
) -> tuple[list[PersonRecord], Step]:
    """
    For each VIAF record with NKC ID, fetch the corresponding AUT record.
    """
    candidates = []
    for viaf_record in viaf_records:
        nkc_id = viaf_record.authority_ids.get("NKC")
        if not nkc_id:
            continue
        with aut_connection_generator() as aut_connection:
            person_record = search_aut_by_id(aut_connection, nkc_id)
        if not person_record:
            continue

        person_record = extract_person_info(person_record, "AUT")
        person_record.viaf_record_id = viaf_record.viaf_record_id
        person_record.authority_ids = viaf_record.authority_ids
        candidates.append(person_record)

    logger.info(f"Fetched {len(candidates)} AUT records based on NKC IDs from VIAF")
    step = Step(
        kind=StepKind.AUTHORITY_SEARCH,
        description=f"Vyhledávání v AUT podle NKC ID získaných z VIAF. Nalezeno {len(candidates)} záznamů.",
    )
    return candidates, step


def search_aut_candidates(
    services: WorkflowServices, person_name_raw: str, inverted_person_name: str
) -> tuple[list[PersonRecord], Step]:
    """
    Search AUT directly for both raw and inverted name forms (surname, firstname).
    Returns AUT records and provenance step.
    """
    # Z39.50 search
    with services.get_aut_connection() as aut_conn:
        aut_candidates_raw, _ = search_for_person_AUT(
            aut_conn, person_name_raw, or_surname=False
        )

        aut_candidates_inverted, _ = search_for_person_AUT(
            aut_conn, inverted_person_name, or_surname=False
        )

    # anakon search
    aut_candidates_raw_anakon, _ = search_for_person_AUT_anakon(person_name_raw)
    aut_candidates_inverted_anakon, _ = search_for_person_AUT_anakon(
        inverted_person_name
    )

    ids = []
    candidates_MARC_records = []
    candidates_info = []
    for candidate_MARC in (
        aut_candidates_raw
        + aut_candidates_inverted
        + aut_candidates_raw_anakon
        + aut_candidates_inverted_anakon
    ):
        if candidate_MARC.record_id not in ids:
            ids.append(candidate_MARC.record_id)
            candidate_info = extract_person_info(candidate_MARC, "AUT")
            candidates_MARC_records.append(candidate_MARC)
            candidates_info.append(candidate_info)

    step = Step(
        kind=StepKind.AUTHORITY_SEARCH,
        description=f"Vyhledávání v AUT pro jmenné varianty: {person_name_raw} a {inverted_person_name}. Nalezeno {len(candidates_info)} záznamů.",
    )
    return candidates_info, step


def merge_and_deduplicate_candidates(
    viaf_aut_candidates: list[PersonRecord], direct_aut_candidates: list[PersonRecord]
) -> list[PersonRecord]:
    """
    Merge candidates from VIAF and direct AUT search, removing duplicates.
    VIAF candidates take precedence (they have more metadata).
    """
    merged = viaf_aut_candidates
    viaf_ids = {c.record_id for c in viaf_aut_candidates if c.record_id}

    added_count = 0
    for candidate in direct_aut_candidates:
        if candidate.record_id not in viaf_ids:
            merged.append(candidate)
            added_count += 1

    if added_count > 0:
        logger.info(f"Added {added_count} unique AUT candidates not found via VIAF")

    return merged


def disambiguate_and_attach_candidates(
    services: WorkflowServices,
    candidates: list[PersonRecord],
    extracted_bib_data: BibliographyRecord,
    roles: list[Role],
    field: MARCDataField,
    steps_so_far: list[Step],
    authorized_person_name: str,
) -> None:
    """
    Run LLM disambiguation, create MARC candidates, and attach to field.
    Mutates the field by adding candidates.
    """
    logger.info(f"Starting LLM disambiguation for {len(candidates)} candidates")

    record_assessments_results = []
    for i in range(0, len(candidates), 15):
        logger.info(
            f" - Candidates {i + 1} to {min(i + 15, len(candidates))}: "
            f"{', '.join([c.name_field.a or 'unknown' for c in candidates[i : i + 15]])}"
        )
        batch_candidates = candidates[i : i + 15]
        disambiguation_result = disambiguate_LLM(
            services.llm_api,
            services.text_model,
            batch_candidates,
            extracted_bib_data,
            roles,
        )
        record_assessments_results.extend(disambiguation_result.record_assessments)

    candidate_str = "kandidát"
    if len(record_assessments_results) > 1 and len(record_assessments_results) < 5:
        candidate_str = "kandidáty"
    elif len(record_assessments_results) >= 5:
        candidate_str = "kandidátů"
    step_disambiguation = Step(
        kind=StepKind.DISAMBIGUATION,
        description=f"Přiřazení pravděpodobností shody pro {len(record_assessments_results)} {candidate_str} pomocí LLM.",
    )

    all_steps = steps_so_far + [step_disambiguation]
    MARC_candidates = create_MARC_person_candidates(
        candidates,
        record_assessments_results,
        authorized_person_name,
        all_steps,
        roles,
    )

    logger.info(
        f"Added {len(MARC_candidates)} MARC candidates to field {field.MARC_code}"
    )
    field.candidates.extend(MARC_candidates)


def add_person_candidates(
    aut_connection,
    services,
    extracted_bib_data: BibliographyRecord,
    person_name_raw: str,
    field: MARCDataField,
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
    inverted_person_name = NameConverter.to_inverted_form(person_name_raw)

    # Step 1: VIAF search
    viaf_records, step_viaf = search_viaf_candidates(
        person_name_raw, inverted_person_name
    )

    # Step 2: Fetch AUT from VIAF
    viaf_aut_candidates, step_viaf_aut = fetch_aut_from_viaf_records(
        services.get_aut_connection, viaf_records
    )

    # Step 3: Direct AUT search
    direct_aut_candidates, step_aut = search_aut_candidates(
        services, person_name_raw, inverted_person_name
    )
    # Step 4: Merge and deduplicate
    all_candidates = merge_and_deduplicate_candidates(
        viaf_aut_candidates, direct_aut_candidates
    )
    logger.info(
        f"Total unique AUT candidates found (pre-filtering): {len(all_candidates)}"
    )
    # Step 5: Filter candidates
    filtered_candidates = filter_candidates(
        inverted_person_name, extracted_bib_data.year_of_publishing, all_candidates
    )
    logger.info(f"Total AUT candidates after filtering: {len(filtered_candidates)}")

    if not filtered_candidates:
        logger.info(f"No candidates found for {person_name_raw}, skipping")
        return

    # Step 6: Disambiguate and create MARC candidates
    disambiguate_and_attach_candidates(
        services,
        filtered_candidates,
        extracted_bib_data,
        roles,
        field,
        steps_so_far + [step_viaf, step_viaf_aut, step_aut],
        inverted_person_name,
    )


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
    filtered_by_lack_of_name = 0
    passed = 0

    for person_record in person_info:
        if person_record.name_field.a is None:
            filtered_by_lack_of_name += 1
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
        f"{filtered_by_date} filtered by date, {filtered_by_lack_of_name} filtered by lack of name"
    )
    return candidates


def _subfields_for_100(ar: PersonRecord, roles: list[Role]) -> list[MARCSubfield]:
    subfields: list[MARCSubfield] = []
    if ar.name_field.a:
        subfields.append(MARCSubfield(code="a", value=ar.name_field.a))
    if ar.name_field.d:
        subfields.append(MARCSubfield(code="d", value=ar.name_field.d))
    if ar.record_id:
        subfields.append(MARCSubfield(code="7", value=ar.record_id))

    for role in roles:
        subfields.append(MARCSubfield(code="4", value=role.value))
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
        MARC_representation=MARCFieldValue(ind1=ind1, ind2="", subfields=subfields),
        scoring_features={
            "levenshtein_name": FeatureValue(value=levenshtein_name_sim),
            "disambiguation_score": FeatureValue(value=match_probability),
        },
        provenance=steps,
        score=match_probability,
    )


def create_MARC_person_candidates(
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

        step_disambiguation = Step(
            kind=StepKind.DISAMBIGUATION,
            description=(
                f"Kandidát {assessment.record_id}: "
                f"Přiřazená pravděpodobnost: {assessment.match_probability:.3f}, "
                f"Zdůvodnění: {assessment.reasoning}"
            ),
        )
        steps = steps_search + [step_disambiguation]
        MARC_candidate = _candidate_from_person(
            person_record,
            assessment.match_probability,
            levenshtein_name_sim,
            steps,
            assessment.MARC_first_indicator,
            roles,
        )
        candidates.append(MARC_candidate)

    logger.info(
        f"Created {len(candidates)} MARC candidates. Skipped: {low_probability_count} (low probability), "
        f"{missing_record_count} (missing record)"
    )
    return candidates
