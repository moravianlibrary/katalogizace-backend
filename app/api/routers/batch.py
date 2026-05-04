from app.domain.enums.sort import TimestampSortField, SortOrder
from app.models import BatchState
from fastapi import APIRouter, Body, Depends, Query, status, Request
from typing import Annotated

from app.api.authz import (
    require_batch_permissions,
    require_role,
    _default_batch_id_provider,
)
from app.schemas.api.responses import (
    PaginatedBatchesResponse,
)
from app.api.auth_operations import get_current_user
import logging
from app.services.batch_service import BatchService
from app.schemas.user.user import (
    UserInfo,
    BatchPermissionRequest,
)
from app.schemas.batch import BatchDetail, BatchDetailWithBooks, BatchInfo
from app.schemas.api.requests import CreateBatchRequest, UpdateBatchRequest
from app.schemas.api.responses import (
    BatchPermissionAddResponse,
    BatchPermissionDeleteResponse,
    BatchPermissionUpdateResponse,
)
from app.domain.enums.user import UserPermission, UserRole

from app.api.limiter import limiter
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/batches", tags=["batches"])


@router.post(
    "/",
    response_model=BatchDetail,
    dependencies=[Depends(require_role(UserRole.USER))],
    status_code=status.HTTP_201_CREATED,
)

@limiter.limit("100/minute")
async def create_batch(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_data: CreateBatchRequest,
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Create a new batch.
    """
    return await batch_service.create_batch(batch_data, created_by=current_user.email, creator_id=current_user.id)


@router.get(
    "/",
    response_model=PaginatedBatchesResponse,
    dependencies=[Depends(require_role(UserRole.USER))],
)
@limiter.limit("1000/minute")
async def get_batches_paginated(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
    search_query: Annotated[str | None, Query(description="Search by title or description")] = None, 
    batch_state: Annotated[
        BatchState | None, Query(description="Filter by task state")
    ] = None,
    filter_owned_by_user: Annotated[bool, Query()] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    sort_by: Annotated[TimestampSortField, Query(description="The field to sort_by")] = TimestampSortField.MODIFIED_AT,
    sort_order: Annotated[SortOrder, Query(description="The order of sorting (asc / desc)")] = SortOrder.DESC,
):
    """
    Retrieve all batches the user has access to.
    """
    email = current_user.email if filter_owned_by_user else None

    batches, total, has_next, has_prev = await batch_service.get_batches_paginated(
        page=page,
        page_size=page_size,
        email=email,
        user_id=current_user.id,
        role=current_user.role,
        search_query=search_query,
        batch_state=batch_state,
        sort_by=sort_by,
        sort_order=sort_order
    )

    return PaginatedBatchesResponse(
        batches=batches,
        total=total,
        page=page,
        page_size=page_size,
        has_next=has_next,
        has_prev=has_prev,
    )

@router.get(
    "/info",
    response_model=list[BatchInfo],
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
@limiter.limit("1000/minute")
async def get_batch_info(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Retrieve batch list.
    """
    return await batch_service.get_all_batches_info()

@router.get(
    "/{batch_id}",
    response_model=BatchDetailWithBooks,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.READ], batch_id_provider=_default_batch_id_provider
            )
        )
    ],
)
@limiter.limit("1000/minute")
async def get_batch(
    request: Request,
    batch_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Retrieve a specific batch by its ID.
    """

    return await batch_service.get_batch_by_id(batch_id)


@router.patch(
    "/{batch_id}",
    response_model=BatchDetail,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.EDIT], batch_id_provider=_default_batch_id_provider
            )
        )
    ],
)
@limiter.limit("100/minute")
async def update_batch(
    request: Request,
    batch_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    update_data: UpdateBatchRequest,
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Update a batch's metadata (name and/or description).
    """
    return await batch_service.update_batch(batch_id, update_data)


@router.delete(
    "/{batch_id}",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.DELETE], batch_id_provider=_default_batch_id_provider
            )
        )
    ],
)
@limiter.limit("100/minute")
async def delete_batch(
    request: Request,
    batch_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Delete a batch including all its books.
    """
    return await batch_service.delete_batch(batch_id)


@router.get(
    "/{batch_id}/members",
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.EDIT], batch_id_provider=_default_batch_id_provider
            )
        )

    ]
)
@limiter.limit("1000/minute")
async def get_batch_members(
    request: Request,
    batch_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    return await batch_service.get_batch_members(batch_id)


@router.post(
    "/{batch_id}/members",
    response_model=BatchPermissionAddResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.EDIT], batch_id_provider=_default_batch_id_provider
            )
        )
    ]
)
@limiter.limit("100/minute")
async def bulk_add_batch_members(
    request: Request,
    batch_id: int,
    permission_requests: list[BatchPermissionRequest],
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """Adds members with their permissions to the batch"""
    num_permissions_inserted = await batch_service.bulk_add_batch_members(
        batch_id, permission_requests
    )
    return BatchPermissionAddResponse(num_permissions_added=num_permissions_inserted)


@router.patch(
    "/{batch_id}/members",
    response_model=BatchPermissionUpdateResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.EDIT], batch_id_provider=_default_batch_id_provider
            )
        )
    ]
)
@limiter.limit("100/minute")
async def bulk_update_batch_members(
    request: Request,
    batch_id: int,
    permission_requests: list[BatchPermissionRequest],
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """Updates group members and their permissions."""
    num_permissions_updated = await batch_service.bulk_update_batch_members(
        batch_id, permission_requests
    )
    return BatchPermissionUpdateResponse(
        num_permissions_updated=num_permissions_updated
    )


@router.delete(
    "/{batch_id}/members",
    response_model=BatchPermissionDeleteResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.EDIT], batch_id_provider=_default_batch_id_provider
            )
        )
    ]
)
@limiter.limit("100/minute")
async def bulk_delete_batch_members(
    request: Request,
    batch_id: int,
    user_ids: Annotated[list[int], Body()],
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """Removes members (their permissions) from batch"""
    num_permissions_deleted = await batch_service.bulk_delete_batch_members(
        batch_id, user_ids
    )
    return BatchPermissionDeleteResponse(
        num_permissions_deleted=num_permissions_deleted
    )
