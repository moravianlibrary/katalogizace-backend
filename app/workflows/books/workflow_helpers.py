import logging
from typing import Any

from hatchet_sdk import Context
from app.schemas.workflow.context import WorkflowContext


logger = logging.getLogger(__name__)


def _get_parent_output(ctx: Context, parents: list[str] | None) -> dict[str, Any]:
    if not parents:
        raise ValueError("Parent task is required for assign_bib_info")

    parent_task_name = parents[0]
    parent_task_output = ctx.task_output(parent_task_name)
    logger.debug("Retrieved output from parent task: %s", parent_task_name)
    return parent_task_output


def _parse_workflow_context(ctx: Context, parents: list[str] | None) -> WorkflowContext:
    parent_task_output = _get_parent_output(ctx, parents)
    try:
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
            parent_task_output
        )
        logger.debug("Successfully validated workflow context from parent task")
        return workflow_ctx
    except Exception as exc:
        logger.error("Failed to validate workflow context: %s", exc, exc_info=True)
        raise


