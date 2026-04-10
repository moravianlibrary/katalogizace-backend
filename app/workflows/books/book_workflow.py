from hatchet_sdk import Hatchet, ClientConfig
from app.workflows.workflow_services import WorkflowServices
import logging
from app.workflows.books.tasks.preprocess_images.task import register as register_preprocess
from app.workflows.books.tasks.assign_bib_info.task import register as register_bib_assign
from app.workflows.books.tasks.query_catalogues.task import register as register_query_catalogues
from app.workflows.books.tasks.postprocessing.task import register as register_postprocessing
from app.core.settings import get_worker_settings

hatchet = Hatchet(config=ClientConfig(logger=logging.getLogger()))

worker_settings = get_worker_settings()
hatchet.config.host_port = worker_settings.hatchet_client_host

services = WorkflowServices()

book_workflow = hatchet.workflow(name="book_workflow")


preprocess_task = register_preprocess(book_workflow, services)

assign_bib_info_task = register_bib_assign(
    book_workflow, services, parents=[preprocess_task]
)
query_catalogues_task = register_query_catalogues(
    book_workflow, services, parents=[assign_bib_info_task]
)

postprocessing_task = register_postprocessing(
    book_workflow,
    services,
    parents=[query_catalogues_task],
)

from app.workflows.books.tasks.on_failure_task.task import handle_workflow_failure

book_workflow.on_failure_task()(handle_workflow_failure)
