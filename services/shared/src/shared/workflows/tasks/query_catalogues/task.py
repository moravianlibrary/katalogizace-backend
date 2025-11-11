from hatchet_sdk import Context
from datetime import timedelta
from shared.models.workflow.context import WorkflowContext
import logging
from .query_catalogues_helpers import (
    search_for_existing_records,
)
from shared.workflows.services import Services
from .create_candidates import process_people

LEV_MIN = 0.65
BIRTH_BUFFER = 10

logger = logging.getLogger(__name__)


def register(workflow, services: Services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=4))
    async def query_catalogues(input, ctx: Context) -> WorkflowContext:
        logger.info(f"Starting query_catalogues task for book: {input.book_id}")

        if not parents or len(parents) == 0:
            logger.error("No parent task provided for query_catalogues")
            raise ValueError("Parent task is required for query_catalogues")

        try:
            parent_task_output = ctx.task_output(parents[0])
            logger.debug(f"Retrieved output from parent task: {parents[0]}")
            workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
                parent_task_output
            )
            logger.debug("Successfully validated workflow context from parent task")
        except Exception as e:
            raise e

        extracted_bib_data = workflow_ctx.raw_extracted_bibliography
        logger.info(
            f"Searching for existing records: title='{extracted_bib_data.title}', "
            f"authors={extracted_bib_data.authors}, year={extracted_bib_data.year_of_publishing}, "
            f"isbn={extracted_bib_data.isbn}"
        )

        try:

            def search_operation():
                with services.get_skc_connection() as skc_conn:
                    return search_for_existing_records(
                        skc_conn,
                        extracted_bib_data.title,
                        extracted_bib_data.authors,
                        extracted_bib_data.year_of_publishing,
                        extracted_bib_data.isbn,
                    )

            existing_records = services.with_z3950_retry(
                search_operation,
                max_retries=3,
                operation_name=f"Search existing records for '{extracted_bib_data.title}'",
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
            logger.error(
                f"Failed to complete query_catalogues task for book {input.book_id}: {e}",
                exc_info=True,
            )
            raise e

        return workflow_ctx

    return query_catalogues
