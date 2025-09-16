from hatchet_sdk import Context


def register(workflow, services, parents=None):
    @workflow.task(parents=parents)
    def postprocessing(input, ctx: Context) -> dict:
        return {"result": "postprocessing completed"}

    return postprocessing
