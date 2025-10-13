"""Database service layer for book operations."""

from typing import Optional, Any
from pymongo.database import Database
from shared.models.schemas import BookRecord, BookRecordInfo, TaskState
import logging

logger = logging.getLogger(__name__)


class BookService:
    """Service class for book-related database operations."""

    def __init__(self, db: Database):
        self.db = db
        self.collection = db.book_records

    async def get_book_by_id(
        self, book_id: str, include_marc_record: bool = True
    ) -> Optional[BookRecord]:
        """
        Retrieve a book record by ID.

        Args:
            book_id: The book UUID
            include_marc_record: whether to include marc data in the response
        """
        projection = None
        if not include_marc_record:
            projection = {"marc_record": 0}

        result = await self.collection.find_one({"_id": book_id}, projection)  # type: ignore
        if not result:
            return None

        result["id"] = result.pop("_id")
        return BookRecord.model_validate(result)

    async def get_books_by_batch(self, batch_id: str) -> list[BookRecordInfo]:
        """
        Retrieve all books in a batch
        """
        projection = {
            "_id": 1,
            "created_at": 1,
            "modified_at": 1,
            "state": 1,
            "image_ids": 1,
            "hatchet_workflow_id": 1,
            "batch_id": 1,
            "error_message": 1,
            # marc_record
        }

        cursor = self.collection.find({"batch_id": batch_id}, projection)
        books = []
        async for doc in cursor:  # type: ignore
            doc["id"] = str(doc.pop("_id"))
            books.append(BookRecordInfo.model_validate(doc))
        return books

    async def get_books_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        state: Optional[TaskState] = None,
        batch_id: Optional[str] = None,
    ) -> tuple[list[BookRecordInfo], int]:
        """
        Retrieve books with pagination.
        Returns (books, total_count).

        """
        query: dict[str, Any] = {}
        if state:
            query["state"] = state
        if batch_id:
            query["batch_id"] = batch_id

        total = await self.collection.count_documents(query)  # type: ignore

        skip = (page - 1) * page_size

        projection = {
            "_id": 1,
            "created_at": 1,
            "modified_at": 1,
            "state": 1,
            "image_ids": 1,
            "hatchet_workflow_id": 1,
            "batch_id": 1,
            "error_message": 1,
        }

        cursor = (
            self.collection.find(query, projection)
            .sort("created_at", -1)
            .skip(skip)
            .limit(page_size)
        )
        books = []
        async for doc in cursor:  # type: ignore
            doc["id"] = str(doc.pop("_id"))
            print(doc)
            books.append(BookRecordInfo.model_validate(doc))

        return books, total

    async def update_book_state(
        self, book_id: str, state: TaskState, error_message: Optional[str] = None
    ) -> bool:
        """Update the state of a book record."""
        update_doc: dict[str, Any] = {"state": state}
        if error_message:
            update_doc["error_message"] = error_message

        result = await self.collection.update_one(  # type: ignore
            {"_id": book_id}, {"$set": update_doc}
        )
        return result.modified_count > 0

    async def update_book_result(
        self, book_id: str, marc_record: dict, state: TaskState = TaskState.completed
    ) -> bool:
        """Update the book record with the final MARC result."""
        result = await self.collection.update_one(  # type: ignore
            {"_id": book_id}, {"$set": {"marc_record": marc_record, "state": state}}
        )
        return result.modified_count > 0

    async def get_batch_state_counts(self, batch_id: str) -> dict[str, int]:
        """Get count of books in each state for a batch."""
        pipeline = [
            {"$match": {"batch_id": batch_id}},
            {"$group": {"_id": "$state", "count": {"$sum": 1}}},
        ]

        counts: dict[str, int] = {}
        async for doc in self.collection.aggregate(pipeline):  # type: ignore
            counts[doc["_id"]] = doc["count"]

        return counts
