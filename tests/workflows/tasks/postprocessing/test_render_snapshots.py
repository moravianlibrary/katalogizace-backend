from app.schemas.MARC.fields import (
    MARC008Field,
    MARCDataField,
    MARCFieldCandidate,
    MARCFieldValue,
    MARCSubfield,
)
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.workflow.context import WorkflowContext
from app.schemas.workflow.provenance import Stage, Step, StepKind
from app.workflows.books.tasks.postprocessing.render import (
    render_MARC_json,
    render_MARC_json_candidates,
    render_MARC_text,
    select_best_candidates,
)


def _candidate(
    candidate_id: str,
    score: float,
    ind1: str | None,
    ind2: str | None,
    subfields: list[tuple[str, str]],
) -> MARCFieldCandidate:
    return MARCFieldCandidate(
        id=candidate_id,
        score=score,
        is_extracted=True,
        MARC_representation=MARCFieldValue(
            ind1=ind1,
            ind2=ind2,
            subfields=[
                MARCSubfield(code=code, value=value) for code, value in subfields
            ],
        ),
        provenance=[
            Step(
                kind=StepKind.EXTRACTION,
                description=f"Generated candidate {candidate_id}",
            )
        ],
    )


def _workflow_context() -> WorkflowContext:
    return WorkflowContext(
        book_id=42,
        raw_extracted_bibliography=BibliographyRecord(
            title="Deterministic snapshots",
            authors=["Snapshot Tester"],
            year_of_publishing=2024,
            language="cze",
        ),
        field_008=MARC008Field(value_008="1234567890123456789012345678901234567890"),
        data_fields={
            "100": [
                MARCDataField(
                    id="field-100-main-author",
                    MARC_code="100",
                    repeatable=False,
                    stage=Stage.DRAFT,
                    candidates=[
                        _candidate(
                            "cand-100-a",
                            0.42,
                            "1",
                            " ",
                            [("a", "Novak, Jan"), ("e", "author")],
                        ),
                        _candidate(
                            "cand-100-b",
                            0.95,
                            "1",
                            " ",
                            [("a", "Novak, Jan"), ("d", "1970-"), ("e", "author")],
                        ),
                    ],
                )
            ],
            "245": [
                MARCDataField(
                    id="field-245-title",
                    MARC_code="245",
                    repeatable=False,
                    stage=Stage.DRAFT,
                    candidates=[
                        _candidate(
                            "cand-245-a",
                            0.88,
                            "1",
                            "0",
                            [
                                ("a", "Deterministic snapshots"),
                                ("c", "Snapshot Tester"),
                            ],
                        )
                    ],
                )
            ],
            "260": [
                MARCDataField(
                    id="field-260-empty",
                    MARC_code="260",
                    repeatable=True,
                    stage=Stage.DRAFT,
                    candidates=[],
                )
            ],
        },
    )


def test_select_best_candidates_snapshot(snapshot):
    workflow_ctx = _workflow_context()

    select_best_candidates(workflow_ctx.data_fields)

    assert render_MARC_json_candidates(workflow_ctx.control_fields, workflow_ctx.data_fields) == snapshot


def test_render_marc_json_snapshot(snapshot):
    workflow_ctx = _workflow_context()
    select_best_candidates(workflow_ctx.data_fields)

    assert render_MARC_json(workflow_ctx) == snapshot


def test_render_marc_text_snapshot(snapshot):
    workflow_ctx = _workflow_context()
    select_best_candidates(workflow_ctx.data_fields)
    marc_json = render_MARC_json(workflow_ctx)

    assert render_MARC_text(marc_json) == snapshot


def test_render_marc_json_skips_missing_selected_candidate_snapshot(snapshot):
    workflow_ctx = _workflow_context()
    select_best_candidates(workflow_ctx.data_fields)

    workflow_ctx.data_fields["245"][0].selected_candidate_id = "cand-245-missing"

    assert render_MARC_json(workflow_ctx) == snapshot
