from app.schemas.MARC.fields import MARCFieldCandidate, MARCSubfield, MARCFieldValue
from app.schemas.catalogues.anakon import AggregationItem
from app.schemas.workflow.provenance import Step, StepKind
import Levenshtein

def create_aggregation_candidate(query: str, steps: list[Step], total_count: int, aggregation_item: AggregationItem) -> MARCFieldCandidate:
    steps = steps.copy()
    edition = aggregation_item.value
    subfields = [MARCSubfield(code="a", value=edition.strip())]

    step_catalogue = Step(kind=StepKind.AUTHORITY_SEARCH, description="Vyhledávání v anakonu")
    steps.append(step_catalogue)
    lev_ratio = Levenshtein.ratio(query.lower().strip(), edition.lower().strip())
    score = (lev_ratio + (aggregation_item.count / total_count)) / 2

    return MARCFieldCandidate(
        provenance=steps,
        is_extracted=False,
        score=score,
        MARC_representation=MARCFieldValue(ind1=None, ind2=None, subfields=subfields),
    )

