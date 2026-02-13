from hatchet_sdk import Context
from app.schemas.workflow.state import ProcessState
from hatchet_sdk.exceptions import TaskRunError
from app.workflows.workflow import digitization_workflow
from app.workflows.tasks.preprocess_images.task import preprocess_task
from app.workflows.tasks.assign_bib_info.task import assign_bib_info_task
from app.workflows.tasks.query_catalogues.task import query_catalogues_task
from app.workflows.tasks.postprocessing.task import postprocessing_task
from app.workflows.workflow_services import WorkflowServices
import logging

logger = logging.getLogger(__name__)
services = WorkflowServices()


@digitization_workflow.on_failure_task()
async def handle_workflow_failure(input, ctx: Context) -> dict:
    """
    This task runs when any task in the workflow fails (e.g. due to timeouts).
    Updates the book state to FAILED in the database.
    """
    workflow_input = ctx.workflow_input
    book_id = (
        workflow_input.get("book_id")
        if isinstance(workflow_input, dict)
        else getattr(workflow_input, "book_id", None)
    )

    logger.error(f"Workflow failed for book {book_id}")

    error_message = "Workflow failed"
    failed_task_name = "unknown"

    for task in [
        preprocess_task,
        # OCR_task,
        assign_bib_info_task,
        query_catalogues_task,
        postprocessing_task,
    ]:
        error = ctx.get_task_run_error(task)
        if error and isinstance(error, TaskRunError):
            error_message = f"Task {task.name} failed: {error.exc}"
            failed_task_name = task.name
            logger.error(f"Error details: {error_message}")
            break

    if book_id:
        try:
            async with services.db_session_scope() as db_services:
                await db_services.book_service.update_book_process_state(
                    book_id, ProcessState.FAILED, error_message
                )
            logger.info(f"Successfully updated book {book_id} state to FAILED")
        except Exception as e:
            logger.error(f"Failed to update database state for book {book_id}: {e}")
    else:
        logger.error("Could not extract book_id from workflow input")

    return {
        "book_id": book_id,
        "status": "failed",
        "failed_task": failed_task_name,
        "error": error_message,
    }
