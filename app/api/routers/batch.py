from fastapi import APIRouter, Depends, HTTPException, Query, status
from typing import Annotated


from app.models.api.responses import (
    BatchesResponse,
    BatchCreateResponse,
    BookStatusResponse,
)
from app.db.db_operations import DBBatchService, DBBookService
from app.api.deps import get_db
from app.api.auth_operations import get_current_user
import logging

from app.models.schemas.batch import Batch
from app.models.schemas.user import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/batches", tags=["batches"])


@router.post("/", response_model=BatchCreateResponse)
async def create_batch(
    current_user: Annotated[User, Depends(get_current_user)],
    name: str = "Nová dávka",
    description: str | None = None,
    db=Depends(get_db),
):
    """
    Create a new batch.
    """
    service = DBBatchService(db)
    batch = await service.create_batch(
        name=name, description=description, created_by=current_user.email
    )
    logger.info(f"Batch {batch.batch_id} created by {current_user}")
    return batch


@router.get("/", response_model=BatchesResponse)
async def get_batches(
    current_user: Annotated[User, Depends(get_current_user)],
    filter_owned_by_user: Annotated[bool, Query()] = False,
    db=Depends(get_db),
):
    """
    Retrieve all batches.
    """

    service = DBBatchService(db)
    if filter_owned_by_user:
        batches_cursor = service.collection.find(
            {"created_by": current_user.email}
        ).sort("created_at", -1)
    else:
        batches_cursor = service.collection.find().sort("created_at", -1)
    batches = []
    async for batch_doc in batches_cursor:
        batches.append(Batch.model_validate(batch_doc))
    total_count = await service.collection.count_documents({})
    return BatchesResponse(batches=batches, total_count=total_count)


@router.get("/{batch_id}", response_model=BatchCreateResponse)
async def get_batch(
    batch_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Retrieve a specific batch by its ID.
    """

    service = DBBatchService(db)
    batch = await service.collection.find_one({"batch_id": batch_id})
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch with ID {batch_id} not found.",
        )
    batch = Batch.model_validate(batch)
    return batch


@router.get("/{batch_id}/books", response_model=list[BookStatusResponse])
async def get_batch_books(
    batch_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Retrieve all books in a specific batch by its ID.
    """

    batch_service = DBBatchService(db)
    book_service = DBBookService(db)
    batch = await batch_service.get_batch_by_id(batch_id)
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch with ID {batch_id} not found.",
        )

    batch_books_ids = batch.book_ids
    books = []
    for book_id in batch_books_ids:
        logger.info(f"Book ID in batch {batch_id}: {book_id}")
        books.append(await book_service.get_book_by_id(book_id))
    return books
