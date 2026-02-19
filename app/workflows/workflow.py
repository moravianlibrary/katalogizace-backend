from hatchet_sdk import Hatchet, ClientConfig
from .workflow_services import WorkflowServices
import logging
from .tasks.preprocess_images.task import register as register_preprocess
from .tasks.assign_bib_info.task import register as register_bib_assign
from .tasks.query_catalogues.task import register as register_query_catalogues
from .tasks.postprocessing.task import register as register_postprocessing
from app.core.settings import get_worker_settings

hatchet = Hatchet(config=ClientConfig(logger=logging.getLogger()))

worker_settings = get_worker_settings()
hatchet.config.host_port = worker_settings.hatchet_client_host

services = WorkflowServices()

digitization_workflow = hatchet.workflow(name="DigitizationWorkflowDAG")


preprocess_task = register_preprocess(digitization_workflow, services)

# OCR_task = register_OCR(digitization_workflow, services, parents=[preprocess_task])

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

# register @digitization_workflow.on_failure_task.
from .tasks.on_failure_task import task as _on_failure_task  # noqa: F401,E402
