from hatchet_sdk import Hatchet
import os
from app.workflows.workflow import digitization_workflow

hatchet = Hatchet()

hatchet.config.host_port = os.environ["HATCHET_CLIENT_HOST"]
# print(hatchet.config)


def main() -> None:
    worker = hatchet.worker("test-worker", workflows=[digitization_workflow])
    worker.start()


if __name__ == "__main__":
    main()
