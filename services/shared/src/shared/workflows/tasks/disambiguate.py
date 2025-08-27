from hatchet_sdk import Context


def register(workflow, services, parents=None):
    @workflow.task(parents=parents)
    def disambiguate(input, ctx: Context) -> dict:
        return {"resutl": "disambiguation completed"}

    return disambiguate
