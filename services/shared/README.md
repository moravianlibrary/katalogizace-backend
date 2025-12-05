# AI-assisted Katalogizace

This app multimodal Large Language Model (LLM) to serve as a copilot for book catalogers.

## Application structure

The project stack includes [Hatchet task queue](https://github.com/hatchet-dev/hatchet), [MongoDB](https://www.mongodb.com/), [FastAPI](https://fastapi.tiangolo.com/), and [MinIO](https://min.io/).

## Deployment

The project is built using uv and package-managed by ruff. Each building block is containerized into Docker containers.

The whole stack is then deployed jointly using `Kubernetes` and `Helm`.

