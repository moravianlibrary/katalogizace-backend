from hatchet_sdk import Context
from datetime import timedelta
from app.schemas.workflow.context import WorkflowContext
from app.workflows.workflow_services import WorkflowServices
import logging

import asyncio
from app.catalogue.create_candidates import process_people
from app.catalogue.search import run_record_search
from app.workflows.books.workflow_helpers import _parse_workflow_context


LEV_MIN = 0.65
BIRTH_BUFFER = 10

logger = logging.getLogger(__name__)

def register(workflow, services: WorkflowServices, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=7))
    async def query_catalogues(input, ctx: Context) -> WorkflowContext:
        logger.info(f"Starting query_catalogues task for book: {input.book_id}")

        workflow_ctx = _parse_workflow_context(ctx, parents)

        existing_records = await run_record_search(workflow_ctx, services)
        if existing_records:
            try:
                async with services.db_session_scope() as db_services:
                    await db_services.book_service.update_existing_records(
                        input.book_id, existing_records, append_records=True
                    )
            except Exception as e:
                logger.error(
                    "Failed to persist existing records for book %s: %s",
                    input.book_id,
                    e,
                    exc_info=True,
                )
                raise

        try:
            await asyncio.to_thread(process_people, workflow_ctx, services)
            logger.info(
                f"Successfully completed query_catalogues task for book: {input.book_id}"
            )
        except Exception as e:
            logger.error(
                f"Failed to complete query_catalogues task for book {input.book_id}: {e}",
                exc_info=True,
            )

        return workflow_ctx

    return query_catalogues
