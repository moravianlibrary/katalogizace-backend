from pathlib import Path
from app.domain.enums.sort import TimestampSortField, SortOrder
from typing import Annotated, Optional
import asyncio
from app.core.dependencies import get_s3_client, get_presign_s3_client
from app.object_storage.PresignS3Client import PresignS3Client
from app.object_storage.S3Client import S3Client
from app.repositories.book_repository import BookRepository
from app.repositories.warning_repository import WarningRepository
from app.schemas.MARC.records import ExistingMARCRecord
from app.schemas.book import BookRecord, BookRecordInfo
from app.schemas.workflow.context import BookWorkflowInput
from app.schemas.workflow.provenance import Step
from PIL import Image
from PIL import UnidentifiedImageError
from app.domain.enums.workflow import ProcessState, RecordState
from app.domain.enums.image import ImageCategory
from app.schemas.api.responses import (
    BookImageDeleteResponse,
    BookUploadResponse,
    BookImageUploadResponse,
    CandidateProvenanceResponse,
    BookResultResponse,
    BookStatusResponse, BookImageUrlResponse, PresignedPostUploadResponse,
)
from app.exceptions import (
    BookCreationError,
    BookNotFoundError,
    BatchNotFoundError,
    BookNoImagesError,
    WorkflowStartError,
    ImageUploadError,
    ImageTooLargeError,
    UnsupportedImageMediaTypeError,
    InvalidImageContentError,
    ImageDeleteError,
    ImageDownloadError,
    BookProcessingIncompleteError,
    CandidateNotFoundError,
    ImageNotFoundError,
    BookDeletionError,
    ImageIDNotFoundInBook,
)
from fastapi import Depends, UploadFile
from starlette.responses import StreamingResponse
from botocore.exceptions import ClientError
import io
import logging
from app.schemas.workflow.image import BookImage
from app.core.settings import get_common_settings

from app.services.image_service import ImageService

logger = logging.getLogger(__name__)
common_settings = get_common_settings()
if common_settings.max_image_pixels > 0:
    Image.MAX_IMAGE_PIXELS = common_settings.max_image_pixels

ALLOWED_UPLOAD_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/tiff",
    "application/octet-stream",
}


class BookService:
    def __init__(
        self,
        book_repository: Annotated[BookRepository, Depends(BookRepository)],
        warning_repository: Annotated[WarningRepository, Depends(WarningRepository)],
        s3_storage_client: Annotated[S3Client, Depends(get_s3_client)],
        image_service: Annotated[ImageService, Depends(ImageService)],
        presign_s3_storage_client: Annotated[
            PresignS3Client, Depends(get_presign_s3_client)
        ],
    ):
        self.book_repository = book_repository
        self.image_service = image_service
        self.warning_repository = warning_repository
        self.s3_storage_client = s3_storage_client
        self.presign_s3_storage_client = presign_s3_storage_client

    async def get_books_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        process_state: Optional[ProcessState] = None,
        record_state: Optional[RecordState] = None,
        batch_id: int | None = None,
        search_query: str | None = None,
        sort_by: TimestampSortField = TimestampSortField.CREATED_AT,
        sort_order: SortOrder = SortOrder.DESC

    ) -> tuple[list[BookRecordInfo], int, bool, bool]:
        books, total_count = await self.book_repository.get_books_paginated(
            page,
            page_size,
            batch_id=batch_id,
            process_state=process_state,
            record_state=record_state,
            search_query=search_query,
            sort_by=sort_by,
            sort_order=sort_order,
        )

        has_next = page * page_size < total_count
        has_prev = page > 1

        return (
            [BookRecordInfo.from_orm_model(book) for book in books],
            total_count,
            has_next,
            has_prev,
        )

    async def get_book_by_id(self, book_id: int) -> Optional[BookRecord]:
        book = await self.book_repository.get_book_by_id(book_id)
        if not book:
            return None
        return BookRecord.from_orm_model(book)

    async def get_batch_id_for_book(self, book_id: int) -> Optional[int]:
        return await self.book_repository.get_batch_id_for_book(book_id)

    async def update_book_process_state(
        self, book_id: int, new_state: ProcessState, error_message: Optional[str] = None
    ) -> Optional[BookRecord]:
        updated_book = await self.book_repository.update_book_process_state(
            book_id, new_state, error_message
        )
        if not updated_book:
            return None
        return BookRecord.from_orm_model(updated_book)

    async def update_book_extracted_record(
        self, book_id: int, extracted_MARC_record: dict
    ) -> bool:
        was_updated = await self.book_repository.update_book_extracted_record(
            book_id, extracted_MARC_record
        )
        return was_updated

    async def update_book_revision(
        self, book_id: int, revised_record: dict | None = None
    ) -> bool:
        was_updated = await self.book_repository.update_book_revision(
            book_id, revised_record
        )
        return was_updated

    async def update_book_provenance(
        self, book_id: int, provenance_steps: dict[str, list[Step]]
    ) -> bool:
        was_updated = await self.book_repository.update_book_provenance(
            book_id, provenance_steps
        )
        return was_updated

    async def update_hatchet_workflow_id(
        self, book_id: int, hatchet_workflow_id: str, new_state: ProcessState
    ) -> Optional[BookRecord]:
        updated_book = await self.book_repository.update_hatchet_workflow_id(
            book_id, hatchet_workflow_id, new_state
        )
        if not updated_book:
            return None
        return BookRecord.from_orm_model(updated_book)

    async def update_existing_records(
        self,
        book_id: int,
        existing_records: list[ExistingMARCRecord],
        append_records: bool = False,
    ) -> bool:
        was_updated = await self.book_repository.update_book_existing_records(
            book_id, existing_records, append_records=append_records
        )
        return was_updated

    async def create_book(
        self,
        batch_id: int,
        batch_service,
        created_by: str | None = None,
        auto_commit: bool = True,
    ) -> BookRecord:
        batch = await batch_service.get_batch_by_id(batch_id)
        if not batch:
            raise BatchNotFoundError(batch_id)

        book_images_bucket = common_settings.book_images_bucket
        new_book = await self.book_repository.create_book(
            batch_id=batch_id,
            created_by=created_by,
            images_bucket=book_images_bucket,
            auto_commit=auto_commit,
        )

        if new_book is None:
            raise BookCreationError("Database insertion failed")

        return BookRecord.from_orm_model(new_book)


    async def upload_book_image_presigned(
        self,
        book_id: int,
        image_service: ImageService,
        db,
        ttl_seconds: int = 300
    ):
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)

        try:
            new_image = await image_service.create_book_image(
                book.book_id, [ImageCategory.UNKNOWN]
            )
            img_key=f"{book_id}/raw/{new_image.image_id}.jpg"
            url_response = self.presign_s3_storage_client.post_signed_url(
                img_key,
                ttl_seconds=ttl_seconds,
                max_content_length=common_settings.max_image_upload_bytes,
            )
            await image_service.commit_images()
        except Exception as e:
            logger.debug(e)
            await db.rollback()
            raise ImageUploadError(filename="", reason="Image DB record could not be created")
        return PresignedPostUploadResponse(
            upload_url=url_response.get("url"),
            image_id = new_image.image_id,
            object_key=img_key,
            fields=url_response.get("fields"),
            expires_in_seconds=ttl_seconds,
            max_upload_bytes=common_settings.max_image_upload_bytes,
        )




    async def upload_book_image(
        self,
        book_id: int,
        image_file: UploadFile,
        image_service: ImageService,
        db,
        auto_commit: bool = True,
    ) -> BookImageUploadResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)

        filename = image_file.filename or "unknown"
        content_type = image_file.content_type
        normalized_content_type = (
            content_type.split(";", 1)[0].strip().lower() if content_type else None
        )
        if (
            normalized_content_type is not None
            and normalized_content_type not in ALLOWED_UPLOAD_CONTENT_TYPES
        ):
            raise UnsupportedImageMediaTypeError(
                filename=filename,
                content_type=content_type,
            )

        try:
            content: bytes = await image_file.read()
            if not content:
                raise InvalidImageContentError(filename, reason="empty file")
            if len(content) > common_settings.max_image_upload_bytes:
                raise ImageTooLargeError(
                    filename=filename,
                    size=len(content),
                    max_size=common_settings.max_image_upload_bytes,
                )
            image_stream = await asyncio.to_thread(self._prepare_image_for_upload, content)

            new_image = await image_service.create_book_image(
                book.book_id, [ImageCategory.UNKNOWN]
            )

            logger.info(
                f"Uploading image {filename} to object storage as {new_image.image_id}"
            )

            try:
                self.s3_storage_client.upload_image(
                    book.book_id,
                    str(new_image.image_id),
                    "raw",
                    image_stream,
                    len(content),
                )
            except ClientError as e:
                await db.rollback()
                logger.error(f"Failed to upload image {filename}: {str(e)}")
                raise ImageUploadError(filename, str(e))

            if auto_commit:
                await image_service.commit_images()
            return BookImageUploadResponse(
                book_id=book.book_id, image_id=new_image.image_id
            )
        except Exception as e:
            if isinstance(
                e,
                (
                    UnidentifiedImageError,
                    Image.DecompressionBombError,
                    OSError,
                    ValueError,
                ),
            ):
                await db.rollback()
                logger.error(f"Failed to decode image {filename}: {str(e)}")
                raise InvalidImageContentError(filename, reason="invalid image payload")
            if not isinstance(e, (ImageUploadError, BookNotFoundError)):
                await db.rollback()
                logger.error(f"Failed to upload image {filename}: {str(e)}")
                raise ImageUploadError(filename, str(e))
            raise e

    def _prepare_image_for_upload(self, content: bytes) -> io.BytesIO:
        image_stream = io.BytesIO(content)
        pil_image = Image.open(image_stream)
        pil_image.load()
        pil_image = pil_image.convert("RGB")

        output_stream = io.BytesIO()
        pil_image.save(output_stream, format="JPEG")

        return output_stream

    async def delete_book_image(
        self, book_id: int, image_id: int, image_service: ImageService
    ) -> BookImageDeleteResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)
        if image_id not in [image_record.image_id for image_record in book.images]:
            raise ImageIDNotFoundInBook(book_id, image_id)

        try:
            self.s3_storage_client.delete_book_image(book_id, str(image_id))
            deleted = await image_service.delete_book_image(image_id)
        except ClientError as e:
            logger.error(
                f"Failed to delete image {image_id} for book {book_id}: {str(e)}"
            )
            raise ImageDeleteError(book_id, image_id, str(e))
        return BookImageDeleteResponse(
            book_id=book.book_id, image_id=image_id, deleted=deleted
        )

    async def start_book_workflow(self, book_id: int, crop: bool = True) -> BookUploadResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)

        images_in_storage_ids = [
            int(Path(img).stem) for img in self.s3_storage_client.list_book_images(book.images_bucket, book.book_id, "raw")
        ]

        for image in book.images:
            if image.image_id not in images_in_storage_ids:
                await self.image_service.delete_book_image(image.image_id)
        
        if (
            not self.s3_storage_client.list_book_images(
                book.images_bucket, book.book_id, "raw"
            )
        ):
            raise BookNoImagesError(book.book_id, book.images_bucket)

        from app.workflows.books.book_workflow import book_workflow

        try:
            workflow_input = BookWorkflowInput(**book.model_dump(), crop=crop)
            workflow_ref = book_workflow.run_no_wait(workflow_input)  # type: ignore
            book.hatchet_workflow_id = str(workflow_ref.workflow_run_id)
            book.process_state = ProcessState.SCHEDULED
        except Exception as e:
            book.process_state = ProcessState.FAILED
            logger.error(f"Failed to start workflow for book {book.book_id}: {str(e)}")
            await self.update_book_process_state(
                book.book_id, ProcessState.FAILED, str(e)
            )
            raise WorkflowStartError(book.book_id, str(e))
        finally:
            if book.hatchet_workflow_id:
                await self.update_hatchet_workflow_id(
                    book.book_id, book.hatchet_workflow_id, book.process_state
                )

        return BookUploadResponse(
            book_id=book.book_id,
            process_state=book.process_state,
            record_state=book.record_state,
            hatchet_workflow_id=book.hatchet_workflow_id,
            batch_id=book.batch_id,
            images=book.images,
            created_at=book.created_at,
        )

    async def rerun_book_workflow(self, book_id: int, crop: bool = True) -> BookUploadResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)

        from app.workflows.books.book_workflow import book_workflow

        try:
            workflow_input = BookWorkflowInput(**book.model_dump(), crop=crop)
            book_workflow_ref = book_workflow.run_no_wait(workflow_input)  # type: ignore
            book.hatchet_workflow_id = str(book_workflow_ref.workflow_run_id)
            book.process_state = ProcessState.SCHEDULED
            book.error_message = None
        except Exception as e:
            book.process_state = ProcessState.FAILED
            logger.error(
                f"Failed to restart workflow for book {book.book_id}: {str(e)}"
            )
            await self.update_book_process_state(
                book.book_id, ProcessState.FAILED, str(e)
            )
            raise WorkflowStartError(book.book_id, str(e))

        if book.hatchet_workflow_id:
            await self.update_hatchet_workflow_id(
                book.book_id, book.hatchet_workflow_id, book.process_state
            )
            # Reset previously found external records so reruns always start clean.
            await self.update_existing_records(book.book_id, [])
            await self.update_book_revision(book.book_id, None)

        return BookUploadResponse(
            book_id=book.book_id,
            process_state=book.process_state,
            record_state=book.record_state,
            hatchet_workflow_id=book.hatchet_workflow_id,
            batch_id=book.batch_id,
            images=book.images,
            created_at=book.created_at,
        )

    async def get_candidate_provenance(
        self, book_id: int, candidate_id: str
    ) -> CandidateProvenanceResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)

        if book.process_state not in [ProcessState.COMPLETED, ProcessState.READY]:
            raise BookProcessingIncompleteError(book.book_id, book.process_state)

        provenance = book.provenance.get(candidate_id)
        if not provenance:
            raise CandidateNotFoundError(book.book_id, candidate_id)

        return CandidateProvenanceResponse(
            book_id=book.book_id,
            candidate_id=candidate_id,
            provenance=[Step.model_validate(step) for step in provenance],
        )

    async def get_book_result(self, book_id: int) -> BookResultResponse:
        book: BookRecord | None = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)

        if book.process_state not in [ProcessState.COMPLETED, ProcessState.READY]:
            raise BookProcessingIncompleteError(book.book_id, book.process_state)

        batch_name = await self.book_repository.get_batch_name_for_book(book_id)
        return BookResultResponse(**book.model_dump(), batch_name=batch_name)

    async def delete_book(self, book_id: int) -> bool:
        book = await self.book_repository.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)

        deleted = await self.book_repository.delete_book(book_id)
        if deleted:
            self.s3_storage_client.delete_book_images(book_id)
        else:
            raise BookDeletionError(book_id)

        return deleted

    async def get_book_status(self, book_id: int) -> BookStatusResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            logger.error(f"Book {book_id} not found")
            raise BookNotFoundError(book_id)
        return BookStatusResponse(**book.model_dump())

    async def submit_book_revision(
        self, book_id: int, revised_record: dict
    ) -> BookUploadResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)

        await self.update_book_revision(book_id, revised_record)
        revised_book = await self.get_book_by_id(book_id)

        if not revised_book:
            raise BookNotFoundError(book_id)

        return BookUploadResponse(
            book_id=revised_book.book_id,
            process_state=revised_book.process_state,
            record_state=revised_book.record_state,
            hatchet_workflow_id=revised_book.hatchet_workflow_id,
            batch_id=revised_book.batch_id,
            images=revised_book.images,
            created_at=revised_book.created_at,
        )

    async def update_book_metadata(
        self, book_id: int, title: str | None, authors: list[str] | None, year_of_publishing: int | None
    ) -> Optional[BookRecord]:
        title = title
        author = (
            ", ".join(authors)
            if authors
            else None
        )
        publishing_year = (
            int(year_of_publishing)
            if year_of_publishing
            else None
        )

        updated_book = await self.book_repository.update_book_extracted_metadata(
            book_id,
            title,
            author,
            publishing_year,
        )
        if not updated_book:
            return None
        return BookRecord.from_orm_model(updated_book)

    async def get_book_image(
        self, book_id: int, image_id: int, thumbnail: bool
    ) -> StreamingResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)
        if image_id not in [image_record.image_id for image_record in book.images]:
            raise ImageIDNotFoundInBook(book_id, image_id)

        image: BookImage | None = await self.image_service.get_image_by_id(image_id)
        if not image:
            raise ImageNotFoundError(book_id, str(image_id))

        if ImageCategory.FIDUCIAL in image.page_categories:
            keys = [f"{book_id}/fiducial/{image_id}.jpg"]
        elif thumbnail:
            keys = [
                f"{book_id}/thumbnails/{image_id}.jpg",
                f"{book_id}/cropped/{image_id}.jpg",
                f"{book_id}/raw/{image_id}.jpg",
            ]
        else:
            keys = [
                f"{book_id}/cropped/{image_id}.jpg",
                f"{book_id}/raw/{image_id}.jpg",
            ]
        last_key = keys[-1]
        image_bytes = None

        try:
            for key in keys:
                image_bytes = self.s3_storage_client.download_file(key)
                print(key)
                if image_bytes is not None:
                    break
        except ClientError as e:
            raise ImageDownloadError(book_id, key, str(e))
        except Exception as e:
            raise ImageDownloadError(book_id, key, str(e))

        if image_bytes is None:
            raise ImageNotFoundError(book_id, last_key)

        return StreamingResponse(io.BytesIO(image_bytes), media_type="image/jpeg")


    async def get_book_image_url(
        self, book_id: int, image_id: int, thumbnail: bool, expiration_seconds: int = 30
    ) -> BookImageUrlResponse:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)
        if image_id not in [image_record.image_id for image_record in book.images]:
            raise ImageIDNotFoundInBook(book_id, image_id)

        image: BookImage | None = await self.image_service.get_image_by_id(image_id)
        if not image:
            raise ImageNotFoundError(book_id, str(image_id))

        if thumbnail:
            key = f"{book_id}/thumbnails/{image_id}.jpg"
        elif ImageCategory.FIDUCIAL in image.page_categories:
            key = f"{book_id}/fiducial/{image_id}.jpg"
        else:
            cropped_key = f"{book_id}/cropped/{image_id}.jpg"
            raw_key = f"{book_id}/raw/{image_id}.jpg"

            key = (
                cropped_key
                if self.presign_s3_storage_client.object_exists(cropped_key)
                else raw_key
            )
        print(key)
        url = self.presign_s3_storage_client.get_signed_url(key, expiration_seconds)
        if url is None:
            raise ImageDownloadError(
                book_id, key, "Could not get a url to the image"
            )
        return BookImageUrlResponse(url=url, expiration_seconds=expiration_seconds)


    async def get_book_warnings(self, book_id: int) -> list[str]:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)
        return book.warnings

    async def add_book_warning(self, book_id: int, warning: str) -> None:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)
        await self.warning_repository.create_warning(book_id, warning)

    async def remove_book_warning(self, book_id: int, warning_id: int) -> None:
        book = await self.get_book_by_id(book_id)
        if not book:
            raise BookNotFoundError(book_id)
        await self.warning_repository.delete_warning(book_id, warning_id)
