from fastapi import APIRouter, Depends, HTTPException, Path, status
from typing import Annotated


from app.models.api.responses import (
    BatchBooksResponse,
    BookStatusResponse,
)
from app.db.db_operations import DBBookService
from app.api.deps import get_db, require_token

import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/batches", tags=["batches"])


@router.get("/{batch_id}/books", response_model=BatchBooksResponse)
async def get_batch_books(
    api_key: Annotated[str, Depends(require_token)],
    batch_id: Annotated[str, Path(description="The UUID of the batch")],
    db=Depends(get_db),
):
    """
    Get all books in a specific batch with their current states.
    """
    service = DBBookService(db)
    books = await service.get_books_by_batch(batch_id)
    logger.info(f"Fetched {len(books)} books for batch {batch_id}")

    if not books:
        logger.error(f"No books found for batch {batch_id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No books found for batch {batch_id}",
        )

    state_counts = await service.get_batch_state_counts(batch_id)

    book_responses = [
        BookStatusResponse(
            book_id=book.book_id,
            record_state=book.record_state,
            process_state=book.process_state,
            created_at=book.created_at,
            modified_at=book.modified_at,
            hatchet_workflow_id=book.hatchet_workflow_id,
            batch_id=book.batch_id,
            images=book.images,
            error_message=book.error_message,
        )
        for book in books
    ]
    logger.info(f"Batch {batch_id} state counts: {state_counts}")

    return BatchBooksResponse(
        batch_id=batch_id,
        books=book_responses,
        total_count=len(books),
        state_counts=state_counts,
    )
