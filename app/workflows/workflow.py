from hatchet_sdk import Hatchet, ClientConfig, Context
import os
from .workflow_services import WorkflowServices
import logging
from .tasks.preprocess_images.task import register as register_preprocess
from .tasks.assign_bib_info.task import register as register_bib_assign
from .tasks.query_catalogues.task import register as register_query_catalogues
from .tasks.postprocessing.task import register as register_postprocessing
from app.schemas.workflow.state import ProcessState
from hatchet_sdk.exceptions import TaskRunError

logging.basicConfig(level=logging.INFO)
root_logger = logging.getLogger()
logger = logging.getLogger(__name__)

hatchet = Hatchet(config=ClientConfig(logger=root_logger))

hatchet.config.host_port = os.environ["HATCHET_CLIENT_HOST"]

services = WorkflowServices()

digitization_workflow = hatchet.workflow(name="DigitizationWorkflowDAG")


preprocess_task = register_preprocess(digitization_workflow, services)

# OCR_task = register_OCR(digitization_workflow, services, parents=[preprocess_task])

# skipping the OCR step for now
assign_bib_info_task = register_bib_assign(
    digitization_workflow, services, parents=[preprocess_task]
)
query_catalogues_task = register_query_catalogues(
    digitization_workflow, services, parents=[assign_bib_info_task]
)

postprocessing_task = register_postprocessing(
    digitization_workflow,
    services,
    parents=[query_catalogues_task],
)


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
            await services.db_book_service.update_book_process_state(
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
