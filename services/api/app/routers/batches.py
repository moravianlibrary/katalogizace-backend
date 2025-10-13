from fastapi import APIRouter, Depends, HTTPException, Path, status
from typing import Annotated

from shared.models.api import BatchBooksResponse, BookStatusResponse

from app.db_operations import BookService
from app.deps import get_db


router = APIRouter(prefix="/batches", tags=["batches"])


@router.get("/{batch_id}/books", response_model=BatchBooksResponse)
async def get_batch_books(
    batch_id: Annotated[str, Path(description="The UUID of the batch")],
    db=Depends(get_db),
):
    """
    Get all books in a specific batch with their current states.
    """
    service = BookService(db)
    books = await service.get_books_by_batch(batch_id)

    if not books:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No books found for batch {batch_id}",
        )

    state_counts = await service.get_batch_state_counts(batch_id)

    book_responses = [
        BookStatusResponse(
            id=book.id,
            state=book.state,
            created_at=book.created_at,
            modified_at=book.modified_at,
            hatchet_workflow_id=book.hatchet_workflow_id,
            batch_id=book.batch_id,
            image_ids=book.image_ids,
            error_message=book.error_message,
        )
        for book in books
    ]

    return BatchBooksResponse(
        batch_id=batch_id,
        books=book_responses,
        total_count=len(books),
        state_counts=state_counts,
    )
