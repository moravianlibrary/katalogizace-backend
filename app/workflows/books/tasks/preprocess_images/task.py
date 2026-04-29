import logging
import asyncio
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from hatchet_sdk import Context
from PIL import Image

from app.schemas.book import BookRecord
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.workflow.context import WorkflowContext
from app.schemas.workflow.image import BookImage, BookImagesClassificationList
from app.domain.enums.workflow import ProcessState
from app.domain.enums.image import ImageCategory
from app.workflows.workflow_services import WorkflowServices
from app.core.settings import get_common_settings

from .classify_pages import assign_page_types, classify_images
from .image_utils import create_thumbnail, preprocess_image
from .physical_description import extract_physical_description
from .upload import upload_image_to_storage

logger = logging.getLogger(__name__)
common_settings = get_common_settings()


@dataclass
class PreprocessSetup:
    db_fiducial_images: list[BookImage]
    db_non_fiducial_by_id: dict[int, BookImage]
    raw_image_names: list[str]
    fiducial_image: Image.Image | None


async def upload_thumbnail(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service: Any,
) -> None:
    image = await asyncio.to_thread(image.convert, "RGB")
    thumb = await asyncio.to_thread(create_thumbnail, image)
    await upload_image_to_storage(
        services,
        book_service,
        book_id,
        thumb,
        str(image_id),
        "thumbnails",
    )


async def upload_processed_image(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service: Any,
) -> None:
    image = await asyncio.to_thread(image.convert, "RGB")
    await upload_image_to_storage(
        services,
        book_service,
        book_id,
        image,
        str(image_id),
        "processed",
    )


async def upload_fiducial_image(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service: Any,
) -> None:
    image = await asyncio.to_thread(image.convert, "RGB")
    await upload_image_to_storage(
        services,
        book_service,
        book_id,
        image,
        str(image_id),
        "fiducial",
    )


async def fetch_fiducial_image(
    services: WorkflowServices, bucket_name: str, book_id: int
) -> Image.Image | None:
    fiducial_image_names = await asyncio.to_thread(
        services.storage.list_book_images,
        bucket_name,
        book_id,
        "fiducial",
    )
    fiducial_images = await asyncio.gather(
        *[
            asyncio.to_thread(services.storage.download_image, key)
            for key in fiducial_image_names
        ]
    )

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
        image_classification=[[ImageCategory.UNKNOWN] for _ in range(processed_count)]
    )


async def process_raw_image(
    key: str,
    book_id: int,
    db_non_fiducial_by_id: dict[int, BookImage],
    services: WorkflowServices,
    book_service: Any,
) -> tuple[Image.Image, int] | None:
    image = await asyncio.to_thread(services.storage.download_image, key)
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

    processed_image = await asyncio.to_thread(preprocess_image, image)
    await upload_processed_image(
        processed_image, book_id, image_id, services, book_service
    )
    await upload_thumbnail(image, book_id, image_id, services, book_service)
    return processed_image, image_id


async def load_preprocess_setup(
    book_id: int,
    images_bucket_name: str,
    services: WorkflowServices,
    db_services: Any,
) -> PreprocessSetup:
    db_images = await db_services.image_service.get_images_by_book_id(book_id, False)
    db_fiducial_images = [
        img for img in db_images if ImageCategory.FIDUCIAL in img.page_categories
    ]
    db_non_fiducial_images = [
        img for img in db_images if ImageCategory.FIDUCIAL not in img.page_categories
    ]
    db_non_fiducial_by_id = {img.image_id: img for img in db_non_fiducial_images}

    logger.info(
        f"Book {book_id} has {len(db_non_fiducial_images)} non-fiducial DB images"
    )

    raw_image_names = await asyncio.to_thread(
        services.storage.list_book_images,
        images_bucket_name,
        book_id,
        "raw",
    )
    fiducial_image = await fetch_fiducial_image(services, images_bucket_name, book_id)

    logger.info(f"Book {book_id} has {len(raw_image_names)} raw images")

    return PreprocessSetup(
        db_fiducial_images=db_fiducial_images,
        db_non_fiducial_by_id=db_non_fiducial_by_id,
        raw_image_names=raw_image_names,
        fiducial_image=fiducial_image,
    )


async def upload_fiducial_thumbnail_if_present(
    book_id: int,
    setup: PreprocessSetup,
    services: WorkflowServices,
    book_service: Any,
) -> None:
    if not (setup.db_fiducial_images and setup.fiducial_image):
        return

    await upload_thumbnail(
        setup.fiducial_image,
        book_id,
        setup.db_fiducial_images[0].image_id,
        services,
        book_service,
    )


async def collect_processed_images(
    book_id: int,
    raw_image_names: list[str],
    db_non_fiducial_by_id: dict[int, BookImage],
    services: WorkflowServices,
    book_service: Any,
) -> tuple[list[Image.Image], list[int]]:
    processed: list[Image.Image] = []
    classification_image_ids: list[int] = []

    for key in raw_image_names:
        processed_result = await process_raw_image(
            key,
            book_id,
            db_non_fiducial_by_id,
            services,
            book_service,
        )
        if not processed_result:
            continue
        processed_img, image_id = processed_result
        processed.append(processed_img)
        classification_image_ids.append(image_id)

    return processed, classification_image_ids


async def run_image_classification(
    processed: list[Image.Image],
    classification_image_ids: list[int],
    book_id: int,
    services: WorkflowServices,
) -> list[BookImage]:
    try:
        image_classification = await asyncio.to_thread(
            classify_images,
            processed,
            services.llm_api,
            services.vision_model,
        )
        return assign_page_types(classification_image_ids, image_classification)
    except Exception as error:
        logger.error(f"Error classifying images for book {book_id}: {error}")
        return assign_page_types(
            classification_image_ids,
            build_fallback_page_types(len(processed)),
        )


async def persist_annotated_fiducial(
    book_id: int,
    annotated_fiducial: Image.Image | None,
    services: WorkflowServices,
    db_services: Any,
) -> None:
    if annotated_fiducial is None:
        return

    annotated_image = await db_services.image_service.create_book_image(
        book_id, [ImageCategory.FIDUCIAL]
    )
    await upload_fiducial_image(
        annotated_fiducial,
        book_id,
        annotated_image.image_id,
        services,
        db_services.book_service,
    )
    await upload_thumbnail(
        annotated_fiducial,
        book_id,
        annotated_image.image_id,
        services,
        db_services.book_service,
    )
    await db_services.image_service.commit_images()


def create_workflow_context(
    book_id: int,
    book_image_types: list[BookImage],
    physical_description: Any,
) -> WorkflowContext:
    return WorkflowContext(
        book_id=book_id,
        images=book_image_types,
        physical_description=physical_description,
        raw_extracted_bibliography=BibliographyRecord(),
        data_fields=dict(),
    )


async def persist_book_updates(
    book_id: int,
    book_image_types: list[BookImage],
    db_services: Any,
) -> None:
    await db_services.book_service.update_book_process_state(
        book_id, ProcessState.IN_PROGRESS
    )

    images_data = [
        (
            page_type_data.image_id,
            [category.value for category in page_type_data.page_categories],
        )
        for page_type_data in book_image_types
    ]
    await db_services.image_service.update_book_images_classification(
        book_id, images_data
    )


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
        images_bucket_name = common_settings.s3_bucket_name
        async with services.db_session_scope() as db_services:
            setup = await load_preprocess_setup(
                input.book_id,
                images_bucket_name,
                services,
                db_services,
            )
            await upload_fiducial_thumbnail_if_present(
                input.book_id,
                setup,
                services,
                db_services.book_service,
            )
            processed, classification_image_ids = await collect_processed_images(
                input.book_id,
                setup.raw_image_names,
                setup.db_non_fiducial_by_id,
                services,
                db_services.book_service,
            )
            book_image_types = await run_image_classification(
                processed,
                classification_image_ids,
                input.book_id,
                services,
            )

            physical_description, annotated_fiducial = await asyncio.to_thread(
                extract_physical_description,
                processed,
                book_image_types,
                classification_image_ids,
                setup.fiducial_image,
                services.llm_api,
                services.vision_model,
            )
            await persist_annotated_fiducial(
                input.book_id,
                annotated_fiducial,
                services,
                db_services,
            )

            workflow_ctx = create_workflow_context(
                input.book_id,
                book_image_types,
                physical_description,
            )
            await persist_book_updates(
                input.book_id,
                book_image_types,
                db_services,
            )

        logger.info(f"Book {input.book_id} processed {len(processed)} images")
        return workflow_ctx

    return preprocess_images
