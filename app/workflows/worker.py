from hatchet_sdk import Hatchet
from app.workflows.books.book_workflow import book_workflow
from app.workflows.articles.article_workflow import article_workflow
from app.logs import setup_logging
from app.core.settings import get_worker_settings

setup_logging()

hatchet = Hatchet()

worker_settings = get_worker_settings()
hatchet.config.host_port = worker_settings.hatchet_client_host


def main() -> None:
    worker = hatchet.worker("test-worker", workflows=[book_workflow, article_workflow])
    worker.start()


if __name__ == "__main__":
    main()
