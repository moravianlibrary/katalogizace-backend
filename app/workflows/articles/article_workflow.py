from hatchet_sdk import Hatchet, ClientConfig
import logging
from app.workflows.workflow_services import WorkflowServices
from app.core.settings import get_worker_settings

from app.workflows.articles.article_task import register as register_article_task
hatchet = Hatchet(config=ClientConfig(logger=logging.getLogger()))


worker_settings = get_worker_settings()
hatchet.config.host_port = worker_settings.hatchet_client_host

services = WorkflowServices()

article_workflow = hatchet.workflow(name="article_workflow_ANL")


article_task = register_article_task(article_workflow, services)
# from app.workflows.books.tasks.on_failure_task.task import handle_workflow_failure
#
# article_workflow.on_failure_task()(handle_workflow_failure)
