import pytest
from fastapi.testclient import TestClient
from app.api.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "katalogizace-api",
        "version": "0.1.0",
    }
