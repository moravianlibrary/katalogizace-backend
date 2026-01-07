import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime
import pytz

from app.api.main import app
from app.api.auth_operations import get_current_user
from app.api.deps import get_db
from app.models.schemas.user import User, Role, Permission
from app.models.schemas.batch import Batch, BatchState
from app.models.schemas.book import BookRecordInfo
from app.models.workflow.state import ProcessState, RecordState

def mock_get_current_user():
    return User(
        email="test@example.com",
        full_name="Test User",
        roles=[Role.USER],
        permissions=[Permission.READ, Permission.WRITE, Permission.DELETE]
    )

@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = mock_get_current_user
    with TestClient(app) as c:
        yield c
    app.dependency_overrides = {}

@pytest.mark.asyncio
async def test_get_batches_pagination(client):
    mock_db = MagicMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    
    mock_batches = [
        Batch(
            batch_id=f"batch-{i}",
            name=f"Batch {i}",
            created_by="test@example.com",
            state=BatchState.CREATED,
            created_at=datetime.now(pytz.timezone("CET")),
            modified_at=datetime.now(pytz.timezone("CET"))
        ) for i in range(5)
    ]
    
    with patch("app.api.routers.batch.DBBatchService") as MockService:
        mock_service_instance = MockService.return_value
        mock_service_instance.get_batches_paginated = AsyncMock(return_value=(mock_batches, 5))
        
        response = client.get("/batches/?page=1&page_size=5")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["batches"]) == 5
        assert data["total_count"] == 5
        mock_service_instance.get_batches_paginated.assert_called_once_with(
            page=1, page_size=5, email=None
        )

@pytest.mark.asyncio
async def test_get_batch_books_pagination(client):
    mock_db = MagicMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    
    batch_id = "test-batch"
    
    mock_books = [
        BookRecordInfo(
            book_id=f"book-{i}",
            batch_id=batch_id,
            process_state=ProcessState.CREATED,
            record_state=RecordState.NEW,
            created_at=datetime.now(pytz.timezone("CET")),
            modified_at=datetime.now(pytz.timezone("CET"))
        ) for i in range(5)
    ]
    
    with patch("app.api.routers.batch.DBBatchService") as MockBatchService:
        with patch("app.api.routers.batch.DBBookService") as MockBookService:
            mock_batch_service = MockBatchService.return_value
            mock_book_service = MockBookService.return_value
            
            mock_batch_service.get_batch_by_id = AsyncMock(return_value=Batch(
                batch_id=batch_id,
                name="Test Batch",
                created_by="test@example.com",
                state=BatchState.CREATED,
                created_at=datetime.now(pytz.timezone("CET")),
                modified_at=datetime.now(pytz.timezone("CET"))
            ))
            
            mock_book_service.get_books_paginated = AsyncMock(return_value=(mock_books, 5))
            mock_book_service.get_batch_state_counts = AsyncMock(return_value={"CREATED": 5})
            
            response = client.get(f"/batches/{batch_id}/books?page=1&page_size=5")
            
            assert response.status_code == 200
            data = response.json()
            assert data["batch_id"] == batch_id
            assert len(data["books"]) == 5
            assert data["total_count"] == 5
            assert data["state_counts"] == {"CREATED": 5}
            
            mock_book_service.get_books_paginated.assert_called_once_with(
                page=1, page_size=5, batch_id=batch_id
            )
