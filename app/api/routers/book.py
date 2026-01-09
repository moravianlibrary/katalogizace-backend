import logging
from fastapi import (
    APIRouter,
)
import os

MINIO_PUBLIC_ENDPOINT = os.getenv("MINIO_PUBLIC_ENDPOINT")

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/books", tags=["books"])


# import logging
# from fastapi import (
#     APIRouter,
#     HTTPException,
#     Path,
#     Query,
#     Depends,
#     Request,
#     status,
#     UploadFile,
# )
# from typing import Optional, Annotated
# from app.schemas.user.user import UserInfo, UserPermission
# from app.api.authz import PermissionChecker
# from app.schemas.workflow.image import BookImage
# from app.schemas.workflow.state import ProcessState, RecordState
# from app.api.deps import get_db, get_minio_client
# from app.api.auth_operations import get_current_user
# import io
# from botocore.exceptions import ClientError
# from starlette.responses import StreamingResponse
# from app.minio_storage.MinIOClient import MinIOClient
# from app.schemas.book import BookRecord
# import pytz
# from datetime import datetime
# from app.schemas.MARC.records import ExistingMARCRecord
# from app.schemas.api.responses import (
#     PaginatedBooksResponse,
#     BookCreateResponse,
#     BookImageUploadResponse,
#     BookStatusResponse,
#     BookUploadResponse,
#     CandidateProvenanceResponse,
#     BookResultResponse,
# )
# from app.schemas.workflow.provenance import Step
# from app.workflows.workflow import digitization_workflow
# from app.utils import create_uuid
# from app.api.limiter import limiter
# import os


# MINIO_PUBLIC_ENDPOINT = os.getenv("MINIO_PUBLIC_ENDPOINT")

# logger = logging.getLogger(__name__)
# router = APIRouter(prefix="/books", tags=["books"])


# @router.get(
#     "/",
#     response_model=PaginatedBooksResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
#     ],
# )
# @limiter.limit("50/minute")
# async def list_books(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     page: Annotated[int, Query(ge=1, description="Page number")] = 1,
#     page_size: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
#     process_state: Annotated[
#         Optional[ProcessState], Query(description="Filter by task state")
#     ] = None,
#     record_state: Annotated[
#         Optional[str], Query(description="Filter by record state")
#     ] = None,
#     batch_id: Annotated[Optional[str], Query(description="Filter by batch ID")] = None,
#     db=Depends(get_db),
# ):
#     """
#     List all books - paginated.

#     Supports filtering by state and batch_id, and returns paginated results.

#     Pagination parameters:

#         - `page`: Page number (1-indexed, default: 1)
#         - `page_size`: Records per page (1-100, default: 20)
#     """
#     service = DBBookService(db)
#     books, total = await service.get_books_paginated(
#         page=page,
#         page_size=page_size,
#         process_state=process_state,
#         record_state=record_state,
#         batch_id=batch_id,
#     )

#     has_next = page * page_size < total
#     has_prev = page > 1

#     logger.info(f"Listing books: page {page}, page_size {page_size}, total {total}")

#     return PaginatedBooksResponse(
#         books=books,
#         total=total,
#         page=page,
#         page_size=page_size,
#         has_next=has_next,
#         has_prev=has_prev,
#     )


# @router.post(
#     "/create",
#     response_model=BookCreateResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
#     ],
# )
# async def create_book_record(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     batch_id: Annotated[str, Query(description="Batch ID")],
#     db=Depends(get_db),
# ):
#     """
#     Create an empty book record.
#     """
#     batch_service = DBBatchService(db)
#     batch = await batch_service.get_batch_by_id(batch_id)
#     if not batch:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Batch with id {batch_id} not found",
#         )

#     book_uuid = create_uuid()
#     book = BookRecord(
#         book_id=book_uuid,
#         images_bucket=os.getenv("MINIO_IMAGES_BUCKET", "images"),
#         process_state=ProcessState.CREATED,
#         record_state=RecordState.NEW,
#         batch_id=batch_id,
#     )

#     try:
#         await db.book_records.insert_one(book.model_dump())
#     except Exception as e:
#         logger.error(f"Failed to create book record {book_uuid}: {e}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail="Failed to create book record",
#         )
#     try:
#         await batch_service.add_book_to_batch(batch_id, book_uuid)
#     except Exception as e:
#         logger.error(f"Failed to add book {book_uuid} to batch {batch_id}: {e}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail="Failed to add book to batch",
#         )
#     logger.info(f"Created book record {book_uuid}")
#     return BookCreateResponse(
#         book_id=book.book_id,
#         process_state=book.process_state,
#         record_state=book.record_state,
#         batch_id=book.batch_id,
#         created_at=book.created_at,
#     )


# @router.post(
#     "/{book_id}/upload-image",
#     response_model=BookImageUploadResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
#     ],
# )
# async def upload_book_image(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     image_file: UploadFile,
#     minio_client=Depends(get_minio_client),
#     db=Depends(get_db),
# ):
#     """
#     Upload a single image for an existing book.
#     """
#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     if not book:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )

#     try:
#         upload_result = await upload_image(image_file, book.book_id, minio_client)
#         if upload_result["status"] != "uploaded":
#             raise HTTPException(
#                 status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#                 detail=f"Failed to upload image: {upload_result.get('error', 'Unknown error')}",
#             )
#         else:
#             book.images.append(BookImage(image_id=upload_result["filename"]))
#             await db.book_records.update_one(
#                 {"book_id": book.book_id},
#                 {"$set": {"images": [img.model_dump() for img in book.images]}},
#             )

#             return BookImageUploadResponse(
#                 book_id=book.book_id, image_id=upload_result["filename"]
#             )
#     except ClientError as e:
#         logger.error(f"Failed to upload image {image_file.filename}: {str(e)}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Failed to upload image: {str(e)}",
#         )


# @router.post(
#     "/{book_id}/start-workflow",
#     response_model=BookUploadResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
#     ],
# )
# async def start_book_workflow(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     minio_client=Depends(get_minio_client),
#     db=Depends(get_db),
# ):
#     """
#     Start the digitization workflow for an existing book.
#     """
#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     if not book:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )
#     if minio_client.list_book_images(book.images_bucket, book.book_id, "raw") == []:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail=f"No images found for book {book.book_id} in bucket {book.images_bucket}",
#         )
#     try:
#         workflow_ref = digitization_workflow.run_no_wait(book)  # type: ignore
#         book.hatchet_workflow_id = str(workflow_ref.workflow_run_id)
#         book.process_state = ProcessState.SCHEDULED
#     except Exception as e:
#         book.process_state = ProcessState.FAILED
#         logger.error(f"Failed to start workflow for book {book.book_id}: {str(e)}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Failed to start workflow: {str(e)}",
#         )
#     finally:
#         await db.book_records.update_one(
#             {"book_id": book.book_id},
#             {
#                 "$set": {
#                     "hatchet_workflow_id": book.hatchet_workflow_id,
#                     "process_state": book.process_state,
#                 }
#             },
#         )

#     return BookUploadResponse(
#         book_id=book.book_id,
#         process_state=book.process_state,
#         record_state=book.record_state,
#         hatchet_workflow_id=book.hatchet_workflow_id,
#         batch_id=book.batch_id,
#         images=book.images,
#         created_at=book.created_at,
#     )


# @router.get(
#     "/{book_id}/status",
#     response_model=BookStatusResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
#     ],
# )
# @limiter.limit("50/minute")
# async def get_book_status(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     db=Depends(get_db),
# ):
#     """
#     Get the current status of a book cataloging task.

#     Returns information about the processing state, timestamps, and any errors.
#     """
#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     logger.info(f"Fetching status for book {book_id}")
#     if not book:
#         logger.error(f"Book {book_id} not found")
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )

#     return BookStatusResponse(**book.model_dump())


# async def upload_image(
#     image_file: UploadFile, book_uuid: str, minio_client: MinIOClient
# ) -> dict:
#     content: bytes = await image_file.read()
#     image_stream = io.BytesIO(content)
#     image_uuid = create_uuid()
#     logger.info(
#         f"Uploading image {image_file.filename} to object storage as {image_uuid}"
#     )
#     try:
#         image_name = minio_client.upload_image(
#             "images", book_uuid, image_uuid, "raw", image_stream, len(content)
#         )
#         return {"filename": image_name, "status": "uploaded"}
#     except ClientError as e:
#         logger.error(f"Failed to upload image {image_file.filename}: {str(e)}")
#         return {"filename": image_file.filename, "status": "failed", "error": str(e)}


# @router.post(
#     "/upload-images",
#     response_model=BookUploadResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
#     ],
# )
# @limiter.limit("10/minute")
# async def upload_book_images(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     image_files: list[UploadFile],
#     batch_id: Annotated[str, Query(description="Batch ID")],
#     db=Depends(get_db),
#     minio_client=Depends(get_minio_client),
# ):
#     """
#     Upload images for cataloging and start the digitization workflow.

#     Args:
#         image_files: List of image files to process
#         batch_id: Optional batch ID to group multiple books together

#     Returns:
#         BookUploadResponse with created book information
#     """
#     batch_service = DBBatchService(db)
#     batch = await batch_service.get_batch_by_id(batch_id)
#     if not batch:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Batch with id {batch_id} not found",
#         )

#     book_uuid = create_uuid()
#     logger.info(f"Received {len(image_files)} images for new book {book_uuid}")

#     # 1. Create a new BookRecord
#     book = BookRecord(
#         book_id=book_uuid,
#         images_bucket=os.getenv("MINIO_IMAGES_BUCKET", "images"),
#         batch_id=batch_id,
#     )

#     # 2. Save the record into db
#     try:
#         result = await db.book_records.insert_one(book.model_dump())
#         logger.info(
#             f"Created book record {book_uuid} in database with id {result.inserted_id}"
#         )
#     except Exception as e:
#         logger.error(f"Failed to create book record {book_uuid}: {e}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail="Failed to create book record",
#         )

#     # 3. Add book to batch
#     try:
#         await batch_service.add_book_to_batch(batch_id, book_uuid)
#     except Exception as e:
#         logger.error(f"Failed to add book {book_uuid} to batch {batch_id}: {e}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail="Failed to add book to batch",
#         )

#     # 4. Upload each image and collect their IDs
#     for image_file in image_files:
#         upload_result = await upload_image(image_file, book_uuid, minio_client)
#         if upload_result["status"] == "uploaded":
#             book.images.append(BookImage(image_id=upload_result["filename"]))

#     # 5. Start the digitization workflow
#     try:
#         logger.info(f"Starting digitization workflow for book {book.book_id}")
#         workflow_ref = digitization_workflow.run_no_wait(book)  # type: ignore
#         book.hatchet_workflow_id = str(workflow_ref.workflow_run_id)
#         book.process_state = ProcessState.SCHEDULED
#     except Exception as e:
#         book.process_state = ProcessState.FAILED
#         logger.error(f"Failed to start workflow for book {book.book_id}: {str(e)}")
#         book.error_message = f"Failed to start workflow: {str(e)}"

#     # 6. update the record with workflow id and new state
#     await db.book_records.update_one(
#         {"book_id": book_uuid},
#         {
#             "$set": {
#                 "hatchet_workflow_id": book.hatchet_workflow_id,
#                 "process_state": book.process_state,
#                 "error_message": book.error_message,
#             }
#         },
#     )

#     return BookUploadResponse(
#         book_id=book.book_id,
#         process_state=book.process_state,
#         record_state=book.record_state,
#         hatchet_workflow_id=book.hatchet_workflow_id,
#         batch_id=book.batch_id,
#         images=book.images,
#         created_at=book.created_at,
#     )


# async def delete_book_transaction(
#     db,
#     book_id: str,
#     batch_id: str,
# ) -> None:
#     """
#     Delete book record and remove from batch in a MongoDB transaction.
#     """
#     session = db.client.start_session()
#     await session.start_transaction()
#     try:
#         if batch_id:
#             result = await db.batches.update_one(
#                 {"batch_id": batch_id},
#                 {
#                     "$pull": {"book_ids": book_id},
#                     "$set": {"modified_at": datetime.now(pytz.timezone("CET"))},
#                 },
#                 session=session,
#             )
#             logger.info(
#                 f"Transaction: Removed book {book_id} from batch {batch_id} "
#                 f"(modified: {result.modified_count})"
#             )

#         delete_result = await db.book_records.delete_one(
#             {"book_id": book_id},
#             session=session,
#         )
#         logger.info(
#             f"Transaction: Deleted book {book_id} "
#             f"(deleted: {delete_result.deleted_count})"
#         )

#         if delete_result.deleted_count == 0:
#             raise Exception(f"Book {book_id} not found in database")

#         await session.commit_transaction()
#     except Exception:
#         await session.abort_transaction()
#         raise
#     finally:
#         await session.end_session()


# @router.delete(
#     "/{book_id}",
#     status_code=status.HTTP_200_OK,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
#     ],
# )
# @limiter.limit("10/minute")
# async def delete_book_record(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     db=Depends(get_db),
#     minio_client=Depends(get_minio_client),
# ):
#     """
#     Delete a book record by its UUID.
#     """
#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     if not book:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )

#     # Delete book and remove from batch in a transaction
#     try:
#         await delete_book_transaction(db, book_id, book.batch_id)
#         logger.info(f"Successfully deleted book {book_id} (transaction committed)")
#     except Exception as e:
#         logger.error(f"Transaction failed for book deletion {book_id}: {e}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Failed to delete book record: {str(e)}",
#         )

#     try:
#         logger.info(f"Deleting images for book {book_id} from object storage")
#         minio_client.delete_book(book.images_bucket, book_id)
#     except ClientError as e:
#         logger.error(f"Failed to delete images for book {book_id}: {str(e)}")
#         logger.warning(
#             f"Book {book_id} deleted from database but image cleanup failed. "
#         )

#     logger.info(f"Completed deletion of book {book_id}")
#     return {"result": f"Book with id {book_id} deleted successfully"}


# @router.post(
#     "/{book_id}/revision",
#     response_model=BookUploadResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
#     ],
# )
# @limiter.limit("10/minute")
# async def submit_book_revision(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     revised_record: ExistingMARCRecord,
#     db=Depends(get_db),
# ):
#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     if not book:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )

#     await service.update_book_revision(book_id, revised_record.model_dump())
#     return BookUploadResponse(
#         book_id=book.book_id,
#         process_state=book.process_state,
#         record_state=book.record_state,
#         hatchet_workflow_id=book.hatchet_workflow_id,
#         batch_id=book.batch_id,
#         images=book.images,
#         created_at=book.created_at,
#     )


# @router.get(
#     "/{book_id}/rerun",
#     response_model=BookUploadResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.WRITE]))
#     ],
# )
# @limiter.limit("10/minute")
# async def rerun_book_workflow(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     db=Depends(get_db),
# ):
#     """
#     Rerun the digitization workflow for a previously uploaded book.

#     Args:
#         book_id: The UUID of the book to rerun the workflow for
#     Returns:
#         BookUploadResponse with updated book information
#     """

#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     if not book:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )

#     try:
#         digitization_workflow_ref = digitization_workflow.run_no_wait(book)  # type: ignore
#         book.hatchet_workflow_id = str(digitization_workflow_ref.workflow_run_id)
#         book.process_state = ProcessState.SCHEDULED
#         book.error_message = None
#     except Exception as e:
#         book.process_state = ProcessState.FAILED
#         logger.error(f"Failed to restart workflow for book {book.book_id}: {str(e)}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Failed to restart workflow: {str(e)}",
#         )

#     return BookUploadResponse(
#         book_id=book.book_id,
#         process_state=book.process_state,
#         record_state=book.record_state,
#         hatchet_workflow_id=book.hatchet_workflow_id,
#         batch_id=book.batch_id,
#         images=book.images,
#         created_at=book.created_at,
#     )


# @router.get(
#     "/{book_id}/{candidate_id}/provenance",
#     response_model=CandidateProvenanceResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
#     ],
# )
# @limiter.limit("50/minute")
# async def get_candidate_provenance(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     candidate_id: Annotated[str, Path(description="The ID of the candidate field")],
#     db=Depends(get_db),
# ):
#     """ "
#     Get the provenance steps for a specific candidate in a book.

#     Returns the list of provenance steps for the candidate if available.
#     Returns 409 if the book processing is not yet completed.
#     404 is returned if the book or candidate doesn't exist.
#     """
#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     if not book:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )

#     if book.process_state not in [ProcessState.COMPLETED, ProcessState.READY]:
#         raise HTTPException(
#             status_code=status.HTTP_409_CONFLICT,
#             detail=f"Book is in state '{book.process_state}', provenance not yet available",
#         )
#     provenance = book.provenance.get(candidate_id)
#     if not provenance:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Candidate with id {candidate_id} not found in book {book_id}",
#         )
#     return CandidateProvenanceResponse(
#         book_id=book.book_id,
#         candidate_id=candidate_id,
#         provenance=[Step.model_validate(step) for step in provenance],
#     )


# @router.get(
#     "/{book_id}/result",
#     response_model=BookResultResponse,
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
#     ],
# )
# @limiter.limit("50/minute")
# async def get_book_result(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     db=Depends(get_db),
# ):
#     """
#     Get the MARC record result for a completed book.

#     Returns the MARC record if available. Returns 404 if book doesn't exist,
#     or 409 if the book processing is not yet completed.
#     """
#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     if not book:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )

#     if book.process_state not in [ProcessState.COMPLETED, ProcessState.READY]:
#         raise HTTPException(
#             status_code=status.HTTP_409_CONFLICT,
#             detail=f"Book is in state '{book.process_state}', result not yet available",
#         )

#     return BookResultResponse(
#         book_id=book.book_id,
#         process_state=book.process_state,
#         record_state=book.record_state,
#         provenance=book.provenance,
#         images=book.images,
#         batch_id=book.batch_id,
#         images_bucket=book.images_bucket,
#         extracted_MARC_record=book.extracted_MARC_record,
#         existing_MARC_records=book.existing_MARC_records,
#         last_edited_record=book.last_edited_record,
#         created_at=book.created_at,
#         modified_at=book.modified_at,
#         error_message=book.error_message,
#     )


# @router.get(
#     "/{book_id}/images/{image_id}",
#     dependencies=[
#         Depends(PermissionChecker(required_permissions=[UserPermission.READ]))
#     ],
# )
# @limiter.limit("90/minute")
# async def get_book_image(
#     request: Request,
#     current_user: Annotated[UserInfo, Depends(get_current_user)],
#     book_id: Annotated[str, Path(description="The UUID of the book")],
#     image_id: Annotated[str, Path(description="The UUID of the image file")],
#     thumbnail: Annotated[bool, Query(description="Whether to fetch thumbnail")] = False,
#     db=Depends(get_db),
#     minio_client=Depends(get_minio_client),
# ):
#     """
#     Stream a specific image directly through the API.

#     This endpoint streams the image bytes through FastAPI, useful when you need
#     additional authentication/authorization logic or cannot use presigned URLs.

#     Args:
#         book_id: The UUID of the book
#         image_key: The image filename

#     Returns:
#         StreamingResponse with the image
#     """
#     service = DBBookService(db)
#     book = await service.get_book_by_id(book_id)

#     if not book:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail=f"Book with id {book_id} not found",
#         )

#     prefix = "thumbnails" if thumbnail else "raw"

#     key = f"{book_id}/{prefix}/{image_id}.jpg"

#     try:
#         image_bytes = minio_client.download_file("images", key)
#         if not image_bytes:
#             logger.warning(f"Image not found: {key} for book {book_id}")
#             raise HTTPException(
#                 status_code=status.HTTP_404_NOT_FOUND,
#                 detail=f"Image {key} not found for book {book_id}",
#             )
#         logger.info(f"Streaming image {key} for book {book_id}")

#     except ClientError as e:
#         logger.error(f"Failed to stream image for book {book_id}: {str(e)}")
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail=f"Failed to retrieve image: {str(e)}",
#         )

#     return StreamingResponse(
#         io.BytesIO(image_bytes),
#         media_type="image/jpeg",
#     )
