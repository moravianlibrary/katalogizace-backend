from hatchet_sdk import Context
from shared.models.pipelineModels import WorkflowContext


def register(workflow, services, parents=None):
    @workflow.task(parents=parents)
    def postprocessing(input, ctx: Context) -> WorkflowContext:
        parent_task_output = ctx.task_output(parents[0])
        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
            parent_task_output
        )

        with open("workflow_ctx_dump.json", "w") as f:
            f.write(workflow_ctx.model_dump_json(indent=2))
        return workflow_ctx

    return postprocessing
