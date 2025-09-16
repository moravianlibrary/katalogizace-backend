from .query_catalogues_helpers import (
    search_for_existing_records,
    search_for_author,
    extract_author_info,
)
from hatchet_sdk import Context
from datetime import timedelta
from shared.models.assign_bib_info import AssignBibInfoOutput
from shared.models.query_catalogues import QueryCataloguesOutput


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def query_catalogues(input, ctx: Context) -> dict:
        parent_task_output = ctx.task_output(parents[0])
        parent_task_output = AssignBibInfoOutput.model_validate(parent_task_output)
        extracted_bib_data = parent_task_output.result
        existing_records_assessment, raw_book_records = search_for_existing_records(
            extracted_bib_data
        )
        raw_author_records = search_for_author(extracted_bib_data)
        author_records = [
            extract_author_info(record_dict) for record_dict in raw_author_records
        ]

        return QueryCataloguesOutput(
            status="Task finished successfully",
            existing_records_assessments=existing_records_assessment,
            author_records=author_records,
            raw_book_records=raw_book_records,
            raw_author_records=raw_author_records,
        )

    return query_catalogues
