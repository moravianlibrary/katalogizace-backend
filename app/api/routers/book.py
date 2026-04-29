from app.domain.enums.sort import TimestampSortField, SortOrder
import logging
from fastapi import (
    APIRouter,
    Path,
    Query,
    Depends,
    Request,
    HTTPException,
    status,
    UploadFile,
)
from typing import Annotated
from app.schemas.user.user import UserInfo
from app.api.authz import (
    require_batch_permissions,
    _default_batch_id_provider,
    batch_id_from_book_id,
)
from app.domain.enums.workflow import ProcessState, RecordState
from app.domain.enums.user import UserPermission
from app.core.dependencies import get_db
from app.api.auth_operations import get_current_user
from app.schemas.MARC.records import ExistingMARCRecord
from app.schemas.api.responses import (
    BookImageDeleteResponse,
    PaginatedBooksResponse,
    BookCreateResponse,
    BookImageUploadResponse,
    BookStatusResponse,
    BookUploadResponse,
    CandidateProvenanceResponse,
    BookResultResponse, BookImageUrlResponse, PresignedPostUploadResponse,
)
from app.services.batch_service import BatchService
from app.services.book_service import BookService
from app.services.image_service import ImageService
from app.api.limiter import limiter
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/books", tags=["books"])
MAX_IMAGES_PER_UPLOAD_REQUEST = 10


@router.get(
    "/",
    response_model=PaginatedBooksResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.READ], batch_id_provider=_default_batch_id_provider
            )
        )
    ],
)
@limiter.limit("500/minute")
async def list_books(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    batch_id: Annotated[int, Query(description="Filter by batch ID")],
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
    sort_by: Annotated[TimestampSortField, Query(description="The field to sort_by")] = TimestampSortField.CREATED_AT,
    sort_order: Annotated[SortOrder, Query(description="The order of sorting (asc / desc)")] = SortOrder.DESC,
    search_query: Annotated[str | None, Query(description="Optional search for title / authors")] = None,
    process_state: Annotated[
        ProcessState | None, Query(description="Filter by task state")
    ] = None,
    record_state: Annotated[
        RecordState | None, Query(description="Filter by record state")
    ] = None,
):
    """
    List all books - paginated.

    Supports filtering by state and batch_id, and returns paginated results.

    Pagination parameters:

        - `page`: Page number (1-indexed, default: 1)
        - `page_size`: Records per page (1-100, default: 20)
    """
    books, total, has_next, has_prev = await book_service.get_books_paginated(
        page=page,
        page_size=page_size,
        process_state=process_state,
        record_state=record_state,
        batch_id=batch_id,
        search_query=search_query,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    return PaginatedBooksResponse(
        books=books,
        total=total,
        page=page,
        page_size=page_size,
        has_next=has_next,
        has_prev=has_prev,
    )


@router.post(
    "/",
    response_model=BookCreateResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.WRITE], batch_id_provider=_default_batch_id_provider
            )
        )
    ],
    status_code=status.HTTP_201_CREATED,
)

@limiter.limit("100/minute")
async def create_book_record(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    batch_id: Annotated[int, Query(description="Batch ID")],
    book_service: Annotated[BookService, Depends(BookService)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
):
    """
    Create an empty book record.
    """
    return await book_service.create_book(
        batch_id, batch_service, created_by=current_user.email
    )


@router.post(
    "/{book_id}/image",
    response_model=BookImageUploadResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.WRITE], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("100/minute")
async def upload_book_image(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    image_service: Annotated[ImageService, Depends(ImageService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    image_file: UploadFile,
    db=Depends(get_db),
):
    """
    Upload a single image for an existing book record.
    """
    return await book_service.upload_book_image(book_id, image_file, image_service, db)


@router.post(
    "/{book_id}/image/presign-upload",
    response_model=PresignedPostUploadResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.WRITE], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
    status_code=status.HTTP_201_CREATED,
)
async def upload_book_image_presigned(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    book_service: Annotated[BookService, Depends(BookService)],
    image_service: Annotated[ImageService, Depends(ImageService)],
    db=Depends(get_db),
):
    return await book_service.upload_book_image_presigned(book_id, image_service, db)

@router.delete(
    "/{book_id}/{image_id}",
    response_model=BookImageDeleteResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.DELETE], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
    status_code=status.HTTP_200_OK,
)

@limiter.limit("100/minute")
async def delete_book_image(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    image_service: Annotated[ImageService, Depends(ImageService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    image_id: Annotated[int, Path(description="The ID of the image file")],
    db=Depends(get_db),
):
    """
    Delete a single image from an existing book record.
    """
    return await book_service.delete_book_image(book_id, image_id, image_service)


@router.post(
    "/{book_id}/workflow",
    response_model=BookUploadResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.WRITE], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
    status_code=status.HTTP_202_ACCEPTED,
)

@limiter.limit("100/minute")
async def start_book_workflow(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    crop: Annotated[bool, Query(description="Whether to crop images during workflow preprocessing")] = False,
):
    """
    Start the digitization workflow for an existing book record.
    """
    return await book_service.start_book_workflow(book_id, crop=crop)


@router.post(
    "/images",
    response_model=BookUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.WRITE], batch_id_provider=_default_batch_id_provider
            )
        )
    ],
)
@limiter.limit("100/minute")
async def upload_book_images(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    image_service: Annotated[ImageService, Depends(ImageService)],
    batch_service: Annotated[BatchService, Depends(BatchService)],
    image_files: list[UploadFile],
    batch_id: Annotated[int, Query(description="Batch ID")],
    db: Annotated[AsyncSession, Depends(get_db)],
    crop: Annotated[bool, Query(description="Whether to crop images during workflow preprocessing")] = False,
):
    if len(image_files) > MAX_IMAGES_PER_UPLOAD_REQUEST:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"A maximum of {MAX_IMAGES_PER_UPLOAD_REQUEST} images is allowed per request"
            ),
        )

    book_id: int | None = None
    uploaded_image_ids: list[int] = []

    try:
        book = await book_service.create_book(
            batch_id, batch_service, created_by=current_user.email, auto_commit=False
        )
        book_id = book.book_id

        for file in image_files:
            uploaded = await book_service.upload_book_image(
                book.book_id, file, image_service, db, auto_commit=False
            )
            uploaded_image_ids.append(uploaded.image_id)
        await db.commit()
    except Exception:
        await db.rollback()
        if book_id is not None:
            for image_id in uploaded_image_ids:
                try:
                    book_service.s3_storage_client.delete_book_image(
                        book_id, str(image_id)
                    )
                except Exception:
                    logger.exception(
                        "Failed cleanup for uploaded image %s on book %s",
                        image_id,
                        book_id,
                    )
        raise

    return await book_service.start_book_workflow(book_id, crop=crop)


@router.get(
    "/{book_id}/status",
    response_model=BookStatusResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.READ], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
)
@limiter.limit("1000/minute")
async def get_book_status(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
):
    """
    Get the current status of a book cataloging task.

    Returns information about the processing state, timestamps, and any errors.
    """
    return await book_service.get_book_status(book_id)


@router.delete(
    "/{book_id}",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.DELETE], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
)
@limiter.limit("50/minute")
async def delete_book_record(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
):
    """
    Delete a book record by its ID.
    """
    await book_service.delete_book(book_id)
    return {"result": f"Book {book_id} deleted successfully"}


@router.post(
    "/{book_id}/revision",
    response_model=BookUploadResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.WRITE], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
)
@limiter.limit("50/minute")
async def submit_book_revision(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    revised_record: ExistingMARCRecord,
    db=Depends(get_db),
):
    """
    Submits a revision of the MARC record for a book.
    """
    return await book_service.submit_book_revision(book_id, revised_record.model_dump())


@router.post(
    "/{book_id}/rerun",
    response_model=BookUploadResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.WRITE], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit("50/minute")
async def rerun_book_workflow(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    book_service: Annotated[BookService, Depends(BookService)],
    crop: Annotated[bool, Query(description="Whether to crop images during workflow preprocessing")] = False,
):
    """
    Rerun the digitization workflow for a previously uploaded book.

    Args:
        book_id: The ID of the book to rerun the workflow for
    Returns:
        BookUploadResponse with updated book information
    """
    return await book_service.rerun_book_workflow(book_id, crop=crop)


@router.get(
    "/{book_id}/{candidate_id}/provenance",
    response_model=CandidateProvenanceResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.READ], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
)

@limiter.limit("1000/minute")
async def get_candidate_provenance(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    candidate_id: Annotated[str, Path(description="The ID of the candidate field")],
):
    """ "
    Get the provenance steps for a specific candidate in a book.

    Returns the list of provenance steps for the candidate if available.
    Returns 409 if the book processing is not yet completed.
    404 is returned if the book or candidate doesn't exist.
    """
    return await book_service.get_candidate_provenance(book_id, candidate_id)


@router.get(
    "/{book_id}/result",
    response_model=BookResultResponse,
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.READ], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
)
@limiter.limit("1000/minute")
async def get_book_result(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    book_service: Annotated[BookService, Depends(BookService)],
):
    """
    Get the MARC record result for a completed book.

    Returns the MARC record if available. Returns 404 if book doesn't exist,
    or 409 if the book processing is not yet completed.
    """
    return await book_service.get_book_result(book_id)


@router.get(
    "/{book_id}/images/{image_id}",
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.READ], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
)
@limiter.limit("1000/minute")

async def get_book_image(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    image_id: Annotated[int, Path(description="The ID of the image file")],
    thumbnail: Annotated[bool, Query(description="Whether to fetch thumbnail")] = False,
):
    """
    Stream a specific image directly through the API.

    Args:
        book_id: The ID of the book
        image_key: The image filename

    Returns:
        StreamingResponse with the image
    """
    return await book_service.get_book_image(book_id, image_id, thumbnail)


@router.get(
    "/{book_id}/images/{image_id}/url",
    dependencies=[
        Depends(
            require_batch_permissions(
                [UserPermission.READ], batch_id_provider=batch_id_from_book_id
            )
        )
    ],
)
@limiter.limit("1000/minute")
async def get_book_image_url(
    request: Request,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    book_service: Annotated[BookService, Depends(BookService)],
    book_id: Annotated[int, Path(description="The ID of the book")],
    image_id: Annotated[int, Path(description="The ID of the image file")],
    thumbnail: Annotated[bool, Query(description="Whether to fetch thumbnail")] = False,
) -> BookImageUrlResponse:
    """
    Stream a specific image directly through the API.

    Args:
        book_id: The ID of the book
        image_key: The image filename

    Returns:
        StreamingResponse with the image
    """
    return await book_service.get_book_image_url(book_id, image_id, thumbnail)
