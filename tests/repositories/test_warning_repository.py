from typing import Any, Generator

import pytest

from app.models.batch import Batch
from app.models.book import Book
from app.models.user import User
from app.models.warnings import BookWarning
from app.repositories.warning_repository import WarningRepository
from tests.test_db import AsyncSessionAdapter, TestingSessionLocal, reset_database


@pytest.fixture
def warning_repository() -> Generator[WarningRepository, Any, Any]:
    reset_database()
    session = TestingSessionLocal()
    adapter = AsyncSessionAdapter(session)
    repo = WarningRepository(db=adapter)
    try:
        yield repo
    finally:
        session.close()


def create_book(*, label: str) -> Book:
    with TestingSessionLocal() as session:
        user = User(
            email=f"{label}@example.com",
            full_name=f"{label} user",
            hashed_password="hashed",
        )
        session.add(user)
        session.flush()

        batch = Batch(
            name=f"batch-{label}",
            description="desc",
            created_by=user.email,
        )
        session.add(batch)
        session.flush()

        book = Book(batch_id=batch.id, created_by=user.email)
        session.add(book)
        session.commit()
        session.refresh(book)
        return book


def create_warning(*, book_id: int, warning: str) -> BookWarning:
    with TestingSessionLocal() as session:
        created = BookWarning(book_id=book_id, warning=warning)
        session.add(created)
        session.commit()
        session.refresh(created)
        return created


@pytest.mark.asyncio
async def test_get_warnings_by_book_id_returns_only_book_warnings(
    warning_repository: WarningRepository,
):
    book_a = create_book(label="warning-a")
    book_b = create_book(label="warning-b")
    a1 = create_warning(book_id=book_a.id, warning="A1")
    a2 = create_warning(book_id=book_a.id, warning="A2")
    create_warning(book_id=book_b.id, warning="B1")

    warnings = await warning_repository.get_warnings_by_book_id(book_a.id)

    assert [warning.id for warning in warnings] == [a1.id, a2.id]
    assert [warning.warning for warning in warnings] == ["A1", "A2"]


@pytest.mark.asyncio
async def test_create_warning_persists_warning(warning_repository: WarningRepository):
    book = create_book(label="warning-create")

    await warning_repository.create_warning(book.id, "Needs review")
    warnings = await warning_repository.get_warnings_by_book_id(book.id)

    assert len(warnings) == 1
    assert warnings[0].warning == "Needs review"


@pytest.mark.asyncio
async def test_delete_warning_deletes_only_targeted_warning(
    warning_repository: WarningRepository,
):
    book_a = create_book(label="warning-delete-a")
    book_b = create_book(label="warning-delete-b")
    to_delete = create_warning(book_id=book_a.id, warning="Delete me")
    keep_a = create_warning(book_id=book_a.id, warning="Keep me")
    keep_b = create_warning(book_id=book_b.id, warning="Keep book B")

    await warning_repository.delete_warning(book_a.id, to_delete.id)

    warnings_a = await warning_repository.get_warnings_by_book_id(book_a.id)
    warnings_b = await warning_repository.get_warnings_by_book_id(book_b.id)

    assert [warning.id for warning in warnings_a] == [keep_a.id]
    assert [warning.id for warning in warnings_b] == [keep_b.id]

