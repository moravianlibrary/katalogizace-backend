"""Database service layer for book operations."""

from datetime import datetime
from typing import Optional, Any
from pymongo.asynchronous.database import AsyncDatabase
import pytz
from app.models.schemas.user import UserInDB
from app.models.schemas.batch import Batch
from app.models.workflow.state import ProcessState, RecordState
from app.models.schemas.book import BookRecord, BookRecordInfo
from app.models.MARC.records import ExistingMARCRecord
from app.models.workflow.provenance import Step
import logging
from app.models.workflow.image import BookImage

logger = logging.getLogger(__name__)


class DBBookService:
    """Service class for book-related database operations."""

    def __init__(self, db: AsyncDatabase):
        self.db = db
        self.collection = db.book_records

    async def get_book_by_id(
        self, book_id: str, include_MARC_record: bool = True
    ) -> Optional[BookRecord]:
        """
        Retrieve a book record by ID.

        Args:
            book_id: The book UUID
            include_MARC_record: whether to include MARC data in the response
        """
        projection = None
        if not include_MARC_record:
            projection = {"extracted_MARC_record": 0}

        result = await self.collection.find_one({"book_id": book_id}, projection)
        if not result:
            return None

        return BookRecord.model_validate(result)

    async def get_books_by_batch(self, batch_id: str) -> list[BookRecordInfo]:
        """
        Retrieve all books in a batch
        """
        projection = {
            "book_id": 1,
            "created_at": 1,
            "modified_at": 1,
            "process_state": 1,
            "record_state": 1,
            "images": 1,
            "hatchet_workflow_id": 1,
            "batch_id": 1,
            "error_message": 1,
            # extracted_MARC_record
        }

        cursor = self.collection.find({"batch_id": batch_id}, projection)
        books = []
        async for doc in cursor:
            books.append(BookRecordInfo.model_validate(doc))
        return books

    async def get_books_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        process_state: Optional[ProcessState] = None,
        record_state: Optional[str] = None,
        batch_id: Optional[str] = None,
    ) -> tuple[list[BookRecordInfo], int]:
        """
        Retrieve books with pagination.
        Returns (books, total_count).

        """
        query: dict[str, Any] = {}
        if process_state:
            query["process_state"] = process_state
        if record_state:
            query["record_state"] = record_state
        if batch_id:
            query["batch_id"] = batch_id

        total = await self.collection.count_documents(query)  # type: ignore

        skip = (page - 1) * page_size

        projection = {
            "book_id": 1,
            "created_at": 1,
            "modified_at": 1,
            "images": 1,
            "process_state": 1,
            "record_state": 1,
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
        async for doc in cursor:
            books.append(BookRecordInfo.model_validate(doc))

        return books, total

    async def update_book_state(
        self,
        book_id: str,
        process_state: ProcessState,
        error_message: Optional[str] = None,
    ) -> bool:
        """Update the state of a book record."""
        update_doc: dict[str, Any] = {
            "process_state": process_state,
            "modified_at": datetime.now(pytz.timezone("CET")),
        }
        if error_message:
            update_doc["error_message"] = error_message

        result = await self.collection.update_one(
            {"book_id": book_id},
            {"$set": update_doc},
        )
        return result.modified_count > 0

    async def update_book_page_types(
        self, book_id: str, image_types: list[BookImage]
    ) -> bool:
        """Update the book record with page type classifications."""
        result = await self.collection.update_one(
            {"book_id": book_id},
            {
                "$set": {
                    "images": [image_type.model_dump() for image_type in image_types],
                    "modified_at": datetime.now(pytz.timezone("CET")),
                }
            },
        )
        return result.modified_count > 0

    async def update_book_result(
        self,
        book_id: str,
        extracted_MARC_record: dict,
        process_state: ProcessState = ProcessState.COMPLETED,
    ) -> bool:
        """Update the book record with the final MARC result."""
        result = await self.collection.update_one(
            {"book_id": book_id},
            {
                "$set": {
                    "extracted_MARC_record": extracted_MARC_record,
                    "process_state": process_state,
                    "modified_at": datetime.now(pytz.timezone("CET")),
                }
            },
        )
        return result.modified_count > 0

    async def update_book_revision(
        self,
        book_id: str,
        revised_record: dict,
    ) -> bool:
        """Update the book record with the revised MARC record."""
        result = await self.collection.update_one(
            {"book_id": book_id},
            {
                "$set": {
                    "last_edited_record": revised_record,
                    "record_state": RecordState.EDITED,
                    "modified_at": datetime.now(pytz.timezone("CET")),
                }
            },
        )
        return result.modified_count > 0

    async def update_book_provenance(
        self,
        book_id: str,
        provenance: dict[str, list[Step]],
    ) -> bool:
        """Update the book record with the provenance information."""
        result = await self.collection.update_one(
            {"book_id": book_id},
            {
                "$set": {
                    "provenance": provenance,
                    "modified_at": datetime.now(pytz.timezone("CET")),
                }
            },
        )
        return result.modified_count > 0

    async def upload_existing_records(
        self, book_id: str, existing_records: list[ExistingMARCRecord]
    ) -> None:
        """Upload existing MARC records associated with a book."""
        result = await self.collection.update_one(
            {"book_id": book_id},
            {
                "$set": {
                    "existing_MARC_records": [
                        record.model_dump() for record in existing_records
                    ],
                    "modified_at": datetime.now(pytz.timezone("CET")),
                }
            },
        )
        if result.modified_count > 0:
            logger.info(
                f"Uploaded {len(existing_records)} existing MARC records for book {book_id}."
            )
        else:
            logger.warning(
                f"Failed to upload existing MARC records for book {book_id}."
            )

    async def get_batch_state_counts(self, batch_id: str) -> dict[str, int]:
        """Get count of books in each state for a batch."""
        pipeline = [
            {"$match": {"batch_id": batch_id}},
            {"$group": {"_id": "$process_state", "count": {"$sum": 1}}},
        ]

        counts: dict[str, int] = {}
        cursor = await self.collection.aggregate(pipeline)
        async for doc in cursor:
            counts[doc["_id"]] = doc["count"]

        return counts


class DBBatchService:
    """Service class for batch-related database operations."""

    def __init__(self, db: AsyncDatabase):
        self.db = db
        self.collection = db.batches

    async def create_batch(
        self, name: str, description: str | None, created_by: str
    ) -> Batch:
        """Create a new batch."""
        from uuid import uuid4
        from app.models.schemas.batch import Batch

        batch_id = str(uuid4())
        batch = Batch(
            batch_id=batch_id, name=name, description=description, created_by=created_by
        )
        await self.collection.insert_one(batch.model_dump())
        logger.info(f"Created new batch with ID {batch_id} by {created_by}")
        return batch

    async def get_batch_by_id(self, batch_id: str) -> Optional[Batch]:
        """Retrieve a batch by its ID."""
        result = await self.collection.find_one({"batch_id": batch_id})
        if not result:
            return None
        return Batch.model_validate(result)

    async def add_book_to_batch(self, batch_id: str, book_id: str) -> None:
        """Add a book to the batch's book list."""
        book_exists = await self.db.book_records.find_one({"book_id": book_id})
        if not book_exists:
            raise ValueError(f"Book {book_id} does not exist")

        result = await self.collection.update_one(
            {"batch_id": batch_id},
            {"$addToSet": {"book_ids": book_id}},
        )
        if result.modified_count > 0:
            logger.info(f"Added book {book_id} to batch {batch_id}")
        else:
            logger.warning(
                f"Book {book_id} already in batch {batch_id} or batch not found"
            )

    async def remove_book_from_batch(self, batch_id: str, book_id: str) -> bool:
        """Remove a book from the batch's book list."""
        result = await self.collection.update_one(
            {"batch_id": batch_id},
            {"$pull": {"book_ids": book_id}},
        )
        if result.modified_count > 0:
            logger.info(f"Removed book {book_id} from batch {batch_id}")
            return True
        logger.warning(f"Failed to remove book {book_id} from batch {batch_id}")
        return False

    async def update_batch(
        self, batch_id: str, name: str | None = None, description: str | None = None
    ) -> Optional[Batch]:
        """Update batch metadata."""
        update_fields = {}
        if name is not None:
            update_fields["name"] = name
        if description is not None:
            update_fields["description"] = description

        if not update_fields:
            return await self.get_batch_by_id(batch_id)

        result = await self.collection.find_one_and_update(
            {"batch_id": batch_id},
            {"$set": update_fields},
            return_document=True,
        )
        if result:
            logger.info(f"Updated batch {batch_id}")
            return Batch.model_validate(result)
        return None

    async def delete_batch(self, batch_id: str, cascade: bool = True) -> dict:
        """Delete a batch with optional cascade to books.

        Args:
            batch_id: The batch ID to delete
            cascade: If True, also delete all books in the batch

        Returns:
            dict with deletion stats
        """
        batch = await self.get_batch_by_id(batch_id)
        if not batch:
            raise ValueError(f"Batch {batch_id} not found")

        stats = {"batch_deleted": False, "books_deleted": 0, "book_ids": []}

        if cascade and batch.book_ids:
            # Delete all books in the batch
            delete_result = await self.db.book_records.delete_many(
                {"book_id": {"$in": batch.book_ids}}
            )
            stats["books_deleted"] = delete_result.deleted_count
            stats["book_ids"] = batch.book_ids
            logger.info(
                f"Cascade deleted {delete_result.deleted_count} books from batch {batch_id}"
            )
        elif batch.book_ids:
            raise ValueError(
                f"Batch {batch_id} contains {len(batch.book_ids)} books. "
                "Set cascade=True to delete books or remove them first."
            )

        # Delete the batch
        await self.collection.delete_one({"batch_id": batch_id})
        stats["batch_deleted"] = True
        logger.info(f"Deleted batch {batch_id}")
        return stats


class DBUserService:
    """Service class for user-related database operations."""

    def __init__(self, db: AsyncDatabase):
        self.db = db
        self.collection = db.users

    async def get_user_by_email(self, email: str) -> Optional[UserInDB]:
        """Retrieve a user by email."""
        result = await self.collection.find_one({"email": email})
        if not result:
            return None
        return UserInDB.model_validate(result)

    async def create_user(self, user: UserInDB) -> None:
        """Create a new user."""
        await self.collection.insert_one(user.model_dump())
        logger.info(f"Created new user with email {user.email}")
