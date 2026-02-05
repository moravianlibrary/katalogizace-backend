from hatchet_sdk import Hatchet
import os
from app.workflows.workflow import digitization_workflow
from app.logs import setup_logging

setup_logging()

hatchet = Hatchet()

hatchet.config.host_port = os.environ["HATCHET_CLIENT_HOST"]


def main() -> None:
    worker = hatchet.worker("test-worker", workflows=[digitization_workflow])
    worker.start()


if __name__ == "__main__":
    main()
