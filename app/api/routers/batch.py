from fastapi import APIRouter, Depends, HTTPException, Query, status
from typing import Annotated
from app.schemas.api.requests import UpdateBatchRequest

from app.api.authz import PermissionChecker
from app.schemas.api.responses import (
    PaginatedBatchesResponse,
    BatchCreateResponse,
    BookStatusResponse,
    BatchBooksResponse,
)
from app.db.DBBatchService import DBBatchService
from app.db.DBBookService import DBBookService
from app.api.deps import get_db, get_minio_client
from app.api.auth_operations import get_current_user
import logging

from app.schemas.user.user import UserPermission, UserInfo


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/batches", tags=["batches"])


@router.post(
    "/",
    response_model=BatchCreateResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
    ],
)
async def create_batch(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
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


@router.get(
    "/",
    response_model=PaginatedBatchesResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
async def get_batches(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    filter_owned_by_user: Annotated[bool, Query()] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db=Depends(get_db),
):
    """
    Retrieve all batches.
    """

    service = DBBatchService(db)
    email_filter = current_user.email if filter_owned_by_user else None
    batches, total = await service.get_batches_paginated(
        page=page, page_size=page_size, email=email_filter
    )
    has_next = (page * page_size) < total
    has_prev = page > 1

    return PaginatedBatchesResponse(
        batches=batches,
        total=total,
        page=page,
        page_size=page_size,
        has_next=has_next,
        has_prev=has_prev,
    )


@router.get(
    "/{batch_id}",
    response_model=BatchCreateResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
async def get_batch(
    batch_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Retrieve a specific batch by its ID.
    """

    service = DBBatchService(db)
    batch = await service.get_batch_by_id(batch_id)
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch with ID {batch_id} not found.",
        )
    return batch


@router.get(
    "/{batch_id}/books",
    response_model=BatchBooksResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
async def get_batch_books(
    batch_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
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

    books, total_count = await book_service.get_books_paginated(
        page=page, page_size=page_size, batch_id=batch_id
    )

    state_counts = await book_service.get_batch_state_counts(batch_id)

    return BatchBooksResponse(
        batch_id=batch_id,
        books=[BookStatusResponse.model_validate(book.model_dump()) for book in books],
        total_count=total_count,
        state_counts=state_counts,
    )


@router.patch(
    "/{batch_id}",
    response_model=BatchCreateResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
    ],
)
async def update_batch(
    batch_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    update_request: UpdateBatchRequest,
    db=Depends(get_db),
):
    """
    Update a batch's metadata (name and/or description).
    """
    service = DBBatchService(db)
    batch = await service.update_batch(
        batch_id=batch_id,
        name=update_request.name,
        description=update_request.description,
        state=update_request.state,
    )

    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch with ID {batch_id} not found.",
        )

    logger.info(f"Batch {batch_id} updated by {current_user.email}")
    return batch


@router.delete(
    "/{batch_id}",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.DELETE]))
    ],
)
async def delete_batch(
    batch_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db=Depends(get_db),
    minio_storage_client=Depends(get_minio_client),
):
    """
    Delete a batch including all its books.
    """
    service = DBBatchService(db)
    batch = await service.get_batch_by_id(batch_id)
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch with ID {batch_id} not found.",
        )

    try:
        await service.delete_batch_transaction(db, batch_id)
        logger.info(f"Batch {batch_id} deleted by {current_user.email}")
        return {
            "result": f"Batch {batch_id} deleted successfully",
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Failed to delete batch {batch_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete batch",
        )
