from hatchet_sdk import Context
from hatchet_sdk.exceptions import TaskRunError
from app.schemas.workflow.state import ProcessState
from app.workflows.books.book_workflow import digitization_workflow

from app.workflows.workflow_services import WorkflowServices
import logging

logger = logging.getLogger(__name__)
services = WorkflowServices()


def _extract_failure_details(task_run_errors) -> tuple[str, str]:
    if not task_run_errors:
        return "unknown", "Workflow failed"

    if isinstance(task_run_errors, dict):
        task_name, serialized_error = next(iter(task_run_errors.items()))
        parsed_error = TaskRunError.deserialize(serialized_error)
        if parsed_error.exc:
            return task_name, f"Task {task_name} failed: {parsed_error.exc}"
        return task_name, "Workflow failed"

    logger.warning(
        "Unexpected type for task_run_errors: %s", type(task_run_errors).__name__
    )
    return "unknown", "Workflow failed"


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

    task_run_errors = getattr(ctx, "task_run_errors", None)
    failed_task_name, error_message = _extract_failure_details(task_run_errors)
    logger.error(f"Error details: {error_message}")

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
