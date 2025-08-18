from hatchet_sdk import Hatchet
import os
from shared.workflows import simple_workflow

hatchet = Hatchet()

hatchet.config.host_port = os.environ["HATCHET_CLIENT_HOST"]
# print(hatchet.config)


def main() -> None:
    worker = hatchet.worker("test-worker", workflows=[simple_workflow])
    worker.start()


if __name__ == "__main__":
    main()
