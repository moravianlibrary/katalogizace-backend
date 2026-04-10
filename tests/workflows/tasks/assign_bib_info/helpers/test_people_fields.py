import uuid

import pytest

from app.schemas.catalogues.authority import ResponsiblePerson, Role
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.workflow.context import WorkflowContext
from app.workflows.books.tasks.assign_bib_info.helpers.people_fields import (
    process_people,
)


def _make_context(people: list[ResponsiblePerson]) -> WorkflowContext:
    return WorkflowContext(
        book_id=77,
        raw_extracted_bibliography=BibliographyRecord(title="People fields snapshots"),
        responsible_persons=people,
    )


@pytest.fixture
def deterministic_candidate_uuids(monkeypatch):
    values = iter(
        [
            uuid.UUID("00000000-0000-0000-0000-000000000001"),
            uuid.UUID("00000000-0000-0000-0000-000000000002"),
            uuid.UUID("00000000-0000-0000-0000-000000000003"),
            uuid.UUID("00000000-0000-0000-0000-000000000004"),
        ]
    )

    monkeypatch.setattr("app.schemas.MARC.fields.uuid.uuid4", lambda: next(values))


def _dump_fields(workflow_ctx: WorkflowContext) -> dict[str, list[dict]]:
    return {
        marc_code: [field.model_dump(mode="json") for field in fields]
        for marc_code, fields in workflow_ctx.data_fields.items()
    }


def test_process_people_snapshot_author_and_contributor(
    snapshot, deterministic_candidate_uuids
):
    workflow_ctx = _make_context(
        [
            ResponsiblePerson(
                id="person-author-main",
                name="Jan Novak",
                lemmatized_name="Jan Novak",
                roles=[Role.AUTHOR],
            ),
            ResponsiblePerson(
                id="person-translator",
                authority_id="nkc12345",
                name="Anna Prekladatelova",
                lemmatized_name="Anna Prekladatelova",
                roles=[Role.TRANSLATOR],
            ),
        ]
    )

    process_people(workflow_ctx)

    assert _dump_fields(workflow_ctx) == snapshot


def test_process_people_snapshot_no_authors_only_contributors(
    snapshot, deterministic_candidate_uuids
):
    workflow_ctx = _make_context(
        [
            ResponsiblePerson(
                id="person-editor",
                authority_id="viaf:987654",
                name="Eva Editorka",
                lemmatized_name="Eva Editorka",
                roles=[Role.EDITOR],
            )
        ]
    )

    process_people(workflow_ctx)

    assert _dump_fields(workflow_ctx) == snapshot
