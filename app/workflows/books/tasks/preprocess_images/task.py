import logging
import asyncio
import io
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any, cast

from hatchet_sdk import Context
from PIL import Image
from PIL.ImageOps import exif_transpose

from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.workflow.context import WorkflowContext, BookWorkflowInput
from app.schemas.workflow.image import BookImage, BookImagesClassificationList
from app.domain.enums.workflow import ProcessState
from app.domain.enums.image import ImageCategory
from app.workflows.workflow_services import WorkflowServices
from app.core.settings import get_common_settings

from .classify_pages import assign_page_types, classify_images, contains_fiducial_mark
from .crop_to_roi import crop_to_roi
from .image_utils import create_thumbnail, preprocess_image
from .physical_description import extract_physical_description
from .upload import upload_image_to_storage

logger = logging.getLogger(__name__)
common_settings = get_common_settings()


@dataclass
class PreprocessSetup:
    db_images_by_id: dict[int, BookImage]
    raw_image_names: list[str]


@dataclass
class ProcessedCollection:
    processed_images: list[Image.Image]
    classification_image_ids: list[int]
    fiducial_image_ids: list[int]
    fiducial_image: Image.Image | None


def download_image_for_preprocessing(storage: Any, key: str) -> Image.Image | None:
    download_file = getattr(storage, "download_file", None)
    if callable(download_file):
        image_bytes = cast(bytes | None, download_file(key))
        if not image_bytes:
            return None

        image = Image.open(io.BytesIO(image_bytes))
        image.load()
        return image

    return storage.download_image(key)


async def upload_thumbnail(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service: Any,
) -> None:
    image = await asyncio.to_thread(exif_transpose(image).convert, "RGB")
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


async def upload_raw_image(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service: Any,
) -> None:
    image = await asyncio.to_thread(exif_transpose(image).convert, "RGB")
    await upload_image_to_storage(
        services,
        book_service,
        book_id,
        image,
        str(image_id),
        "raw",
    )


async def upload_cropped_image(
    image: Image.Image,
    book_id: int,
    image_id: int,
    services: WorkflowServices,
    book_service: Any,
) -> None:
    await upload_image_to_storage(
        services,
        book_service,
        book_id,
        image,
        str(image_id),
        "cropped",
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
    db_images_by_id: dict[int, BookImage],
    services: WorkflowServices,
    book_service: Any,
    crop: bool,
) -> tuple[Image.Image | None, int | None, bool]:
    print(f"CROP: {crop}")
    image = await asyncio.to_thread(
        download_image_for_preprocessing, services.storage, key
    )
    if image is None:
        logger.warning(f"Image {key} for book {book_id} is empty, skipping")
        return None, None, False

    image_id = parse_image_id(key, book_id)
    if image_id is None:
        return None, None, False

    if image_id not in db_images_by_id:
        logger.warning(
            f"Raw image {key} (id={image_id}) has no matching DB image for book {book_id}, skipping"
        )
        return None, None, False

    await asyncio.to_thread(exif_transpose, image)

    if crop:
        print(crop)
        image_cropped = await asyncio.to_thread(crop_to_roi, image)
        await upload_cropped_image(image_cropped, book_id, image_id, services, book_service)
        await upload_thumbnail(image_cropped, book_id, image_id, services, book_service)
    else:
        await upload_thumbnail(image, book_id, image_id, services, book_service)


    is_fiducial = await asyncio.to_thread(contains_fiducial_mark, image)
    if is_fiducial:
        await asyncio.to_thread(
            services.storage.move_book_image,
            book_id,
            str(image_id),
            "raw",
            "fiducial",
        )
        await upload_thumbnail(image, book_id, image_id, services, book_service)
        return image, image_id, True

    processed_image = await asyncio.to_thread(preprocess_image, image)
    await upload_processed_image(
        processed_image, book_id, image_id, services, book_service
    )
    return processed_image, image_id, False


async def load_preprocess_setup(
    book_id: int,
    images_bucket_name: str,
    services: WorkflowServices,
    db_services: Any,
) -> PreprocessSetup:
    db_images = await db_services.image_service.get_images_by_book_id(book_id, False)
    db_images_by_id = {img.image_id: img for img in db_images}

    logger.info(
        f"Book {book_id} has {len(db_images)} DB images"
    )

    raw_image_names = await asyncio.to_thread(
        services.storage.list_book_images,
        images_bucket_name,
        book_id,
        "raw",
    )

    logger.info(f"Book {book_id} has {len(raw_image_names)} raw images")

    return PreprocessSetup(
        db_images_by_id=db_images_by_id,
        raw_image_names=raw_image_names,
    )


async def collect_processed_images(
    book_id: int,
    raw_image_names: list[str],
    db_images_by_id: dict[int, BookImage],
    services: WorkflowServices,
    book_service: Any,
    crop: bool,
) -> ProcessedCollection:
    processed_images: list[Image.Image] = []
    classification_image_ids: list[int] = []
    fiducial_image_ids: list[int] = []
    fiducial_image: Image.Image | None = None

    for key in raw_image_names:
        processed_image, image_id, is_fiducial = await process_raw_image(
            key,
            book_id,
            db_images_by_id,
            services,
            book_service,
            crop,
        )
        if image_id is None:
            continue

        if is_fiducial:
            fiducial_image_ids.append(image_id)
            if fiducial_image is None and processed_image is not None:
                fiducial_image = processed_image
            continue

        if processed_image is None:
            continue
        processed_images.append(processed_image)
        classification_image_ids.append(image_id)

    return ProcessedCollection(
        processed_images=processed_images,
        classification_image_ids=classification_image_ids,
        fiducial_image_ids=fiducial_image_ids,
        fiducial_image=fiducial_image,
    )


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


def merge_image_types(
    classified_images: list[BookImage],
    fiducial_image_ids: list[int],
) -> list[BookImage]:
    fiducial_images = [
        BookImage(image_id=image_id, page_categories=[ImageCategory.FIDUCIAL])
        for image_id in fiducial_image_ids
    ]
    return [*classified_images, *fiducial_images]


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
    all_image_types: list[BookImage],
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
        for page_type_data in all_image_types
    ]
    if images_data:
        await db_services.image_service.update_book_images_classification(
            book_id, images_data
        )


def register(workflow, services: WorkflowServices):
    @workflow.task(execution_timeout=timedelta(minutes=4))
    async def preprocess_images(input: BookWorkflowInput, ctx: Context) -> WorkflowContext:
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
            processed_collection = await collect_processed_images(
                input.book_id,
                setup.raw_image_names,
                setup.db_images_by_id,
                services,
                db_services.book_service,
                input.crop,
            )
            non_fiducial_image_types = await run_image_classification(
                processed_collection.processed_images,
                processed_collection.classification_image_ids,
                input.book_id,
                services,
            )
            all_image_types = merge_image_types(
                non_fiducial_image_types, processed_collection.fiducial_image_ids
            )

            physical_description, annotated_fiducial = await asyncio.to_thread(
                extract_physical_description,
                processed_collection.processed_images,
                non_fiducial_image_types,
                processed_collection.classification_image_ids,
                processed_collection.fiducial_image,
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
                non_fiducial_image_types,
                physical_description,
            )
            await persist_book_updates(
                input.book_id,
                all_image_types,
                db_services,
            )

        logger.info(
            "Book %s processed %s non-fiducial images and %s fiducials",
            input.book_id,
            len(processed_collection.processed_images),
            len(processed_collection.fiducial_image_ids),
        )
        return workflow_ctx

    return preprocess_images
