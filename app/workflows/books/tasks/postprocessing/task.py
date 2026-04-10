from hatchet_sdk import Context
import logging
from app.workflows.workflow_services import WorkflowServices
from app.schemas.workflow.context import WorkflowContext
from .render import (
    select_best_candidates,
    render_MARC_json_candidates,
    get_candidates_provenance_dict,
)

logger = logging.getLogger(__name__)


def register(workflow, services: WorkflowServices, parents=None):
    @workflow.task(parents=parents)
    async def postprocessing(input, ctx: Context) -> WorkflowContext:
        logger.info(f"Starting postprocessing task for book: {input.book_id}")

        if parents and len(parents) > 0:
            logger.debug(f"Retrieved output from parent task: {parents[0]}")
            parent_task_output = ctx.task_output(parents[0])
        else:
            logger.debug("No parent task, using input directly")
            parent_task_output = input

        try:
            workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
                parent_task_output
            )
            logger.debug("Successfully validated workflow context")
        except Exception as e:
            logger.error(f"Failed to validate workflow context: {e}", exc_info=True)
            raise

        select_best_candidates(workflow_ctx.data_fields)

        MARC_candidate_json = render_MARC_json_candidates(workflow_ctx.control_fields, workflow_ctx.data_fields)

        async with services.db_session_scope() as db_services:
            # Save MARC record to database and mark as completed
            logger.info(f"Updating database record for book: {workflow_ctx.book_id}")
            try:
                await db_services.book_service.update_book_extracted_record(
                    workflow_ctx.book_id, MARC_candidate_json
                )
                logger.info(
                    f"Database updated successfully for book: {workflow_ctx.book_id}"
                )
            except Exception as e:
                logger.error(
                    f"Failed to update database with MARC record for book {workflow_ctx.book_id}: {e}",
                    exc_info=True,
                )
                raise

            try:
                provenance_dict = get_candidates_provenance_dict(
                    [
                        field
                        for fields in workflow_ctx.data_fields.values()
                        for field in fields
                    ]
                )

                logger.info(
                    f"Provenance information updated successfully for book: {workflow_ctx.book_id}"
                )
                await db_services.book_service.update_book_provenance(
                    workflow_ctx.book_id, provenance_dict
                )
            except Exception as e:
                logger.error(
                    f"Failed to update database with provenance for book {workflow_ctx.book_id}: {e}",
                    exc_info=True,
                )
                raise

        logger.info(
            f"Successfully completed postprocessing task for book: {input.book_id}"
        )
        return workflow_ctx

    return postprocessing
