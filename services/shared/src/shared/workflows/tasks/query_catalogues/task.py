from .query_catalogues_helpers import (
    search_for_existing_records,
    search_for_author,
    extract_author_info,
)
from hatchet_sdk import Context
from datetime import timedelta


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def query_catalogues(input, ctx: Context) -> dict:
        extracted_bib_data = ctx.task_output(parents[0])["result"]
        existing_records_assessment, record_dicts = search_for_existing_records(
            extracted_bib_data
        )
        author_records = search_for_author(extracted_bib_data)
        extracted_author_info = [
            extract_author_info(record_dict) for record_dict in author_records
        ]
        return {
            "result": {
                "extracted_bib_data": extracted_bib_data,
                "existing_records": record_dicts,
                "existing_records_assessment": existing_records_assessment,
                "author_records": author_records,
                "extracted_author_info": extracted_author_info,
            }
        }

    return query_catalogues
