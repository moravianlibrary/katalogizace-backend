from hatchet_sdk import Context, Hatchet
import os
from .models import EmptyModel

hatchet = Hatchet()

hatchet.config.host_port = os.environ["HATCHET_CLIENT_HOST"]
# print(hatchet.config)


simple_workflow = hatchet.workflow(name="SimpleWorkflowDAG")


@simple_workflow.task()
def preprocess_images(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "preprocessing completed"}


@simple_workflow.task(parents=[preprocess_images])
def extract_OCR(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "OCR extraction completed"}


@simple_workflow.task(parents=[extract_OCR])
def assign_bib_info(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "Bib extraction completed"}


@simple_workflow.task(parents=[assign_bib_info])
def query_catalogues(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "catalogue query completed"}


@simple_workflow.task(parents=[query_catalogues])
def disambiguate(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "disambiguation completed"}


@simple_workflow.task(parents=[disambiguate])
def postprocessing(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "workflow completed"}
