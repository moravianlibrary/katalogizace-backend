from hatchet_sdk import Hatchet
from app.workflows.books.book_workflow import digitization_workflow
from app.logs import setup_logging
from app.core.settings import get_worker_settings

setup_logging()

hatchet = Hatchet()

worker_settings = get_worker_settings()
hatchet.config.host_port = worker_settings.hatchet_client_host


def main() -> None:
    worker = hatchet.worker("test-worker", workflows=[digitization_workflow])
    worker.start()


if __name__ == "__main__":
    main()
