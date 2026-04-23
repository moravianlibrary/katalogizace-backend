from app.MARC.helpers import count_non_ordering_characters

from app.workflows.workflow_services import LLMAdapter
import logging
from typing import Optional, Literal
from app.schemas.MARC.fields import (
    MARCDataField,
    MARCSubfield,
    MARCFieldValue,
    MARCFieldCandidate,
)
from app.schemas.workflow.provenance import Step, StepKind, Stage

from app.workflows.books.tasks.assign_bib_info.helpers.llm_helpers import (
    normalize_series_name_llm,
)
from app.schemas.catalogues.anakon import FieldAggregationContext, AggregationItem
from app.workflows.books.tasks.query_catalogues.query_anakon import anakon_aggregate_field_terms



logger = logging.getLogger(__name__)


def aggregate_series_info(series_query: str, field: Literal["490", "810", "830"]) -> tuple[list[AggregationItem], int]:
    mzk_search = anakon_aggregate_field_terms(
        FieldAggregationContext(
            query=series_query,
            field=field,      # or "df_490"
            subfield="a",
            bases=["MZK01", "MZK03"],
            library="mzk",
            limit=20,
        ),
        query_mode="full",
        aggregation_mode="keyword",
        contains=True,
    )
    skc_nkc_search = anakon_aggregate_field_terms((
        FieldAggregationContext(
            query=series_query,
            field=field,
            subfield="a",
            bases=["SKC", "NKC"],
            library="opendata",
            limit=20
        )
    ))
    items_combined = mzk_search.items + skc_nkc_search.items
    deduped_dict = dict()
    total_count = 0
    for item in items_combined:
        deduped_dict[item.value] = deduped_dict.get(item.value, 0) + item.count
        total_count += item.count

    items_deduped = [AggregationItem(value=key, count=count_val) for key, count_val in deduped_dict.items()]

    sorted(items_deduped, key=lambda item: item.count)
    return (items_deduped, total_count)

# print(aggregate_series_info("Veröffentlichungen der Sektion für Rechts- und Staatswissenschaft"))


def series_common_steps(
    series: str, series_normalized_name: str | None, volume: str | None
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
        steps.append(step_normalization)

    return steps


def create_aggregation_candidate(steps: list[Step], total_count: int, aggregation_item: AggregationItem, volume: str | None, field: str, ind1: str | None = "0", ind2: str | None = None) -> MARCFieldCandidate:
    steps = steps.copy()
    series = aggregation_item.value
    subfields = [MARCSubfield(code="a", value=series.strip())]
    if volume:
        if not series.endswith(";"):
            subfields[0].value += " ;"
        subfields.append(MARCSubfield(code="v", value=volume.strip()))
    elif not volume and series.endswith(";"):
        subfields[0].value = subfields[0].value[:-1].strip()

    step_catalogue = Step(kind=StepKind.AUTHORITY_SEARCH, description=f"Vyhledávání v katalogu v poli {field}")
    steps.append(step_catalogue)
    steps.append(get_step_assignment(series, volume))

    return MARCFieldCandidate(
        provenance=steps,
        is_extracted=False,
        score=aggregation_item.count / total_count,
        MARC_representation=MARCFieldValue(ind1=ind1, ind2=ind2, subfields=subfields),
    )
def get_step_assignment(series: str, volume: str | None, field: str = "490") -> Step:
    step_assignment_description = f"Přiřazení MARC pole {field} pro edici {series}"
    if volume:
        step_assignment_description += f" a svazek '{volume}'"
    return Step(
        kind=StepKind.ASSIGNMENT,
        description=step_assignment_description + ".",
    )

def create_extracted_candidate(steps: list[Step], series: str, volume: str | None, ind1: Literal["0", "1"] = "0") -> MARCFieldCandidate:
    steps = steps.copy()
    subfields = [MARCSubfield(code="a", value=series.strip())]
    if volume:
        subfields[0].value += " ;"
        subfields.append(MARCSubfield(code="v", value=volume.strip()))

    steps.append(get_step_assignment(series, volume))

    return MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(ind1=ind1, ind2=None, subfields=subfields),
    )


def assign_series(
    series: Optional[str], volume: Optional[str], llm_client: LLMAdapter, text_model: str
) -> tuple[MARCDataField | None, MARCDataField | None]:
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
        return None, None

    series_normalized = normalize_series_name_llm(series, llm_client, text_model)
    series_name = series_normalized if series_normalized is not None else series
    f830_aggregations, f830_total_count = aggregate_series_info(series_name, "830")
    f490_aggregations, f490_total_count = aggregate_series_info(series_name, "490")
    
    f490_ind1 = "1" if f830_aggregations else "0"
    f490_steps = series_common_steps(series, series_normalized, volume)
    f830_steps = series_common_steps(series, series_normalized, None)

    
    f490_candidates = [create_extracted_candidate(f490_steps, series_name, volume, ind1=f490_ind1)]
    for aggregation in f490_aggregations:
        candidate = create_aggregation_candidate(f490_steps, f490_total_count, aggregation, volume=volume, field="490", ind1=f490_ind1)
        f490_candidates.append(candidate)

    f830_candidates = []
    for aggregation in f830_aggregations:
        f830_ind2= count_non_ordering_characters(aggregation.value)
        candidate = create_aggregation_candidate(f830_steps, f830_total_count, aggregation, volume=None, field="830", ind1=None, ind2=f830_ind2)
        f830_candidates.append(candidate)

    f490 = MARCDataField(
        MARC_code="490",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=f490_candidates,
    )
    f830 = None
    if f830_candidates:
        f830 = MARCDataField(
            MARC_code="830",
            repeatable=True,
            stage=Stage.DRAFT,
            candidates=f830_candidates
        )

    return f490, f830
