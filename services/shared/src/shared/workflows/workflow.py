from hatchet_sdk import Hatchet, ClientConfig
import os
from .services import Services
import logging
from .tasks.preprocess_images.task import register as register_preprocess
from .tasks.extract_OCR.task import register as register_OCR
from .tasks.assign_bib_info.task import register as register_bib_assign
from .tasks.query_catalogues.task import register as register_query_catalogues
from .tasks.disambiguate.task import register as register_disambiguate
from .tasks.postprocessing.task import register as register_postprocessing

logging.basicConfig(level=logging.INFO)
root_logger = logging.getLogger()

hatchet = Hatchet(config=ClientConfig(logger=root_logger))

hatchet.config.host_port = os.environ["HATCHET_CLIENT_HOST"]

services = Services()

digitization_workflow = hatchet.workflow(name="DigitizationWorkflowDAG")

preprocess_task = register_preprocess(digitization_workflow, services)

OCR_task = register_OCR(digitization_workflow, services, parents=[preprocess_task])

assign_bib_info_task = register_bib_assign(
    digitization_workflow, services, parents=[OCR_task]
)
query_catalogues_task = register_query_catalogues(
    digitization_workflow, services, parents=[assign_bib_info_task]
)
disambiguate_task = register_disambiguate(
    digitization_workflow,
    services,
    parents=[query_catalogues_task, assign_bib_info_task],
)
postprocessing_task = register_postprocessing(
    digitization_workflow,
    services,
    parents=[
        preprocess_task,
        OCR_task,
        assign_bib_info_task,
        query_catalogues_task,
        disambiguate_task,
    ],
)
