import os
from pathlib import Path
from hatchet_sdk import Context
import logging
from PIL import Image
from datetime import timedelta
from app.schemas.workflow.context import WorkflowContext
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.book import BookRecord
from app.workflows.tasks.preprocess_images.crop_to_roi import crop_to_roi
from app.workflows.workflow_services import WorkflowServices
from app.schemas.workflow.image import BookImage, BookImagesClassificationList, PageType
from app.schemas.workflow.state import ProcessState
from .image_utils import preprocess_image, create_thumbnail
from .upload import upload_image_to_storage
from .classify_pages import classify_images, assign_page_types
from .physical_description import extract_physical_description

logger = logging.getLogger(__name__)


async def upload_thumbnail(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service,
):
    image = image.convert("RGB")
    thumb = create_thumbnail(image)
    img_id = str(image_id)
    await upload_image_to_storage(
        services,
        book_service,
        book_id,
        thumb,
        img_id,
        "thumbnails",
    )


async def upload_processed_image(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service,
):
    image = image.convert("RGB")
    img_id = str(image_id)
    await upload_image_to_storage(
        services,
        book_service,
        book_id,
        image,
        img_id,
        "processed",
    )


async def upload_fiducial_image(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service,
):
    image = image.convert("RGB")
    img_id = str(image_id)
    await upload_image_to_storage(
        services,
        book_service,
        book_id,
        image,
        img_id,
        "fiducial",
    )


async def fetch_fiducial_image(
    services: WorkflowServices, bucket_name: str, book_id: int
) -> Image.Image | None:
    fiducial_image_names = services.storage.list_book_images(
        bucket_name, book_id, "fiducial"
    )
    fiducial_images = [
        services.storage.download_image(key) for key in fiducial_image_names
    ]

    if fiducial_images:
        return fiducial_images[0]
    return None


def parse_image_id(key: str, book_id: int) -> int | None:
    try:
        return int(Path(key).stem)
    except ValueError:
        logger.warning(
            f"Could not parse image_id from key {key} for book {book_id}, skipping"
        )
        return None


def build_fallback_page_types(processed_count: int) -> BookImagesClassificationList:
    return BookImagesClassificationList(
        image_classification=["Unknown"] * processed_count
    )


async def process_raw_image(
    key: str,
    book_id: int,
    db_non_fiducial_by_id: dict[int, BookImage],
    services: WorkflowServices,
    book_service,
) -> tuple[Image.Image, int] | None:
    image = services.storage.download_image(key)
    if not image:
        logger.warning(f"Image {key} for book {book_id} is empty, skipping")
        return None

    image_id = parse_image_id(key, book_id)
    if image_id is None:
        return None

    if image_id not in db_non_fiducial_by_id:
        logger.warning(
            f"Raw image {key} (id={image_id}) has no matching DB non-fiducial image for book {book_id}, skipping"
        )
        return None

    await upload_processed_image(image, book_id, image_id, services, book_service)
    await upload_thumbnail(image, book_id, image_id, services, book_service)
    return image, image_id


def register(workflow, services: WorkflowServices):
    @workflow.task(execution_timeout=timedelta(minutes=4))
    async def preprocess_images(input: BookRecord, ctx: Context) -> WorkflowContext:
        """
        Task for preprocessing images of a book.

        Args:
            input (BookRecord): The book record containing book ID and image references.
            ctx (Context): The Hatchet task context.
        Returns:
            WorkflowContext: The initialized workflow context object.
        """

        logger.info(f"Starting preprocessing for book {input.book_id}")
        images_bucket_name = os.getenv("MINIO_BUCKET_NAME", "images")

        async with services.db_session_scope() as db_services:
            db_images = await db_services.image_service.get_images_by_book_id(
                input.book_id, False
            )
            db_fiducial_image = list(
                filter(lambda img: img.page_type == PageType.FIDUCIAL, db_images)
            )
            db_non_fiducial_images = list(
                filter(lambda img: img.page_type != PageType.FIDUCIAL, db_images)
            )
            db_non_fiducial_by_id = {
                img.image_id: img for img in db_non_fiducial_images
            }
            logger.info(
                f"Book {input.book_id} has {len(db_non_fiducial_images)} non-fiducial DB images"
            )
            raw_image_names = services.storage.list_book_images(
                images_bucket_name, input.book_id, "raw"
            )
            fiducial_image = await fetch_fiducial_image(
                services, images_bucket_name, input.book_id
            )
            if db_fiducial_image and fiducial_image:
                await upload_thumbnail(
                    fiducial_image,
                    input.book_id,
                    db_fiducial_image[0].image_id,
                    services,
                    db_services.book_service,
                )
            logger.info(f"Book {input.book_id} has {len(raw_image_names)} raw images")

            processed = []
            classification_image_ids: list[int] = []
            for key in raw_image_names:
                processed_result = await process_raw_image(
                    key,
                    input.book_id,
                    db_non_fiducial_by_id,
                    services,
                    db_services.book_service,
                )
                if not processed_result:
                    continue
                processed_img, image_id = processed_result
                processed.append(processed_img)
                classification_image_ids.append(image_id)

            try:
                image_classification = classify_images(
                    processed, services.llm_api, services.vision_model
                )
                book_image_types = assign_page_types(
                    classification_image_ids, image_classification
                )

            except Exception as e:
                logger.error(f"Error classifying images for book {input.book_id}: {e}")
                book_image_types = assign_page_types(
                    classification_image_ids,
                    build_fallback_page_types(len(processed)),
                )

            physical_description, annotated_fiducial = extract_physical_description(
                processed,
                book_image_types,
                classification_image_ids,
                fiducial_image,
                services.llm_api,
                services.vision_model,
            )
            if annotated_fiducial is not None:
                annotated_image = await db_services.image_service.create_book_image(
                    input.book_id, True
                )
                await upload_fiducial_image(
                    annotated_fiducial,
                    input.book_id,
                    annotated_image.image_id,
                    services,
                    db_services.book_service,
                )
                await upload_thumbnail(
                    annotated_fiducial,
                    input.book_id,
                    annotated_image.image_id,
                    services,
                    db_services.book_service,
                )
                await db_services.image_service.commit_images()
            workflow_ctx = WorkflowContext(
                book_id=input.book_id,
                images=book_image_types,
                physical_description=physical_description,
                raw_ocr_text="",
                raw_extracted_bibliography=BibliographyRecord(),
                fields=dict(),
            )

            await db_services.book_service.update_book_process_state(
                input.book_id, ProcessState.IN_PROGRESS
            )

            images_data = [
                (
                    page_type_data.image_id,
                    str(page_type_data.page_type) if page_type_data.page_type else None,
                )
                for page_type_data in book_image_types
            ]
            await db_services.image_service.update_book_images_classification(
                input.book_id, images_data
            )

        logger.info(f"Book {input.book_id} processed {len(processed)} images")
        return workflow_ctx

    return preprocess_images
