from hatchet_sdk import Context
from shared.models.workflow.state import TaskState
from shared.workflows.services import Services
import logging
from shared.models.workflow.context import WorkflowContext
from .render import (
    select_best_candidates,
    render_MARC_json,
    render_MARC_text,
    render_MARC_json_candidates,
    get_candidates_provenance_dict,
)
from .upload import upload_to_object_storage

logger = logging.getLogger(__name__)


def register(workflow, services: Services, parents=None):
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

        select_best_candidates(workflow_ctx)

        MARC_candidate_json = render_MARC_json_candidates(workflow_ctx)
        MARC_record = render_MARC_json(workflow_ctx)
        MARC_text = render_MARC_text(MARC_record)
        try:
            upload_to_object_storage(
                services, workflow_ctx, MARC_text, MARC_record, MARC_candidate_json
            )
        except Exception as e:
            logger.error(f"Failed to upload files to storage: {e}", exc_info=True)
            raise

        logger.info("All files uploaded successfully to storage")

        # Save MARC record to database and mark as completed
        logger.info(f"Updating database record for book: {workflow_ctx.book_id}")
        try:
            await services.db_service.update_book_result(
                workflow_ctx.book_id, MARC_candidate_json, TaskState.COMPLETED
            )
            logger.info(
                f"Database updated successfully for book: {workflow_ctx.book_id}"
            )
        except Exception as e:
            logger.error(
                f"Failed to update database with MARC record for book {workflow_ctx.book_id}: {e}",
                exc_info=True,
            )

        try:
            provenance_dict = get_candidates_provenance_dict(
                [field for fields in workflow_ctx.fields.values() for field in fields]
            )

            logger.info(
                f"Provenance information updated successfully for book: {workflow_ctx.book_id}"
            )
            await services.db_service.update_book_provenance(
                workflow_ctx.book_id, provenance_dict
            )
        except Exception as e:
            logger.error(
                f"Failed to update database with provenance for book {workflow_ctx.book_id}: {e}",
                exc_info=True,
            )

        logger.info(
            f"Successfully completed postprocessing task for book: {input.book_id}"
        )
        return workflow_ctx

    return postprocessing
