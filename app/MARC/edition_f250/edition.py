from app.MARC.helpers.aggregation import create_aggregation_candidate
from app.catalogue.query_anakon import anakon_aggregate_field_terms
from app.schemas.catalogues.anakon import AggregationItem, FieldAggregationContext
from typing import Optional, Literal
from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage


def aggregate_edition_info(edition_query: str, field: Literal["250"] = "250", subfield: Literal["a"] = "a") -> tuple[list[AggregationItem], int]:
    mzk_search = anakon_aggregate_field_terms(
        FieldAggregationContext(
            query=edition_query,
            field=field,      # or "df_490"
            subfield=subfield,
            bases=["MZK01", "MZK03"],
            library="mzk",
            limit=20,
        )
    )
    skc_nkc_search = anakon_aggregate_field_terms((
        FieldAggregationContext(
            query=edition_query,
            field=field,
            subfield=subfield,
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

    items_deduped = sorted(items_deduped, key=lambda item: item.count)
    return (items_deduped, total_count)


def assign_f250_edition(
    edition: Optional[str],
    edition_responsibility: Optional[str],
) -> Optional[MARCDataField]:
    """
    Creates the MARC 250 field for edition information. Based on the extracted edition data.
    Args:
        edition: The edition information extracted from the book
        edition_responsibility: The responsibility information related to the edition, if available
    Returns:
        Optional[MARCDataField]: The assigned MARC field or None if edition is not provided
    """
    if edition is None:
        return None

    extraction_parts = []
    if edition:
        extraction_parts.append(f"vydání '{edition}'")
    if edition_responsibility:
        extraction_parts.append(f"odpovědnost k vydání '{edition_responsibility}'")
    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=f"{' a '.join(extraction_parts).capitalize()} extrahováno z fotografií pomocí vLLM.",
    )
    step_assignment = Step(
        kind=StepKind.ASSIGNMENT,
        description="Přiřazení MARC pole 250 pro údaj o vydání.",
    )
    steps = [step_extraction, step_assignment]

    candidates = []
    subfields = []
    edition_value = edition.strip() 
    if edition_responsibility:
        subfields.append(MARCSubfield(code="b", value=edition_responsibility.strip()))
        edition_value += " /" 
    subfields.insert(0, MARCSubfield(code="a", value=edition_value))
    aggregations, total_count = aggregate_edition_info(edition_query=edition)
    if aggregations:
        for agg in aggregations:
            candidate = create_aggregation_candidate(edition, steps, total_count, agg)
            if candidate.score > 0.4:  # Threshold for considering the candidate
                candidates.append(candidate)


    extracted_candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2=None,
            subfields=subfields,
        ),
    )
    candidates.append(extracted_candidate)
    field = MARCDataField(
        MARC_code="250",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=candidates,
    )

    return field

if __name__ == "__main__":
    from rich import print
    edition_info = assign_f250_edition("IZDANIE PJATOJe", "Jan Novák")
    print(edition_info)

