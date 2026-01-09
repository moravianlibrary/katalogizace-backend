from fastapi import APIRouter, Depends, HTTPException, Query, status
from typing import Annotated

from app.api.authz import PermissionChecker
from app.schemas.api.responses import (
    PaginatedBatchesResponse,
)
from app.api.auth_operations import get_current_user
import logging
from app.services.batch_service import BatchService
from app.schemas.user.user import UserPermission, UserInfo
from app.schemas.batch import BatchInfo, BatchInfoWithBooks
from app.schemas.api.requests import CreateBatchRequest, UpdateBatchRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/batches", tags=["batches"])


@router.post(
    "/",
    response_model=BatchInfo,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
    ],
)
async def create_batch(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_data: CreateBatchRequest,
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Create a new batch.
    """
    batch = await batch_service.create_batch(batch_data, created_by=current_user.email)

    if not batch:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create batch",
        )

    logger.info(
        f"Batch with name {batch.name} and ID {batch.id} created by {current_user}"
    )
    return batch


@router.get(
    "/",
    response_model=PaginatedBatchesResponse,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
async def get_batches_paginated(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
    filter_owned_by_user: Annotated[bool, Query()] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """
    Retrieve all batches.
    """
    email = current_user.email if filter_owned_by_user else None
    batches, total = await batch_service.get_batches_paginated(
        page=page, page_size=page_size, email=email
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
    response_model=BatchInfoWithBooks,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
    ],
)
async def get_batch(
    batch_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Retrieve a specific batch by its ID.
    """

    batch = await batch_service.get_batch_by_id(batch_id)
    print(batch)
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch with ID {batch_id} not found.",
        )
    return batch


@router.patch(
    "/{batch_id}",
    response_model=BatchInfo,
    dependencies=[
        Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
    ],
)
async def update_batch(
    batch_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    update_data: UpdateBatchRequest,
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Update a batch's metadata (name and/or description).
    """
    batch = await batch_service.update_batch(batch_id, update_data)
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
    batch_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Delete a batch including all its books.
    """
    batch = await batch_service.get_batch_by_id(batch_id)
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch with ID {batch_id} not found.",
        )

    try:
        await batch_service.delete_batch(batch_id)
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
