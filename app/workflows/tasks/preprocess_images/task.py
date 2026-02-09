import os
from hatchet_sdk import Context
import logging
from PIL import Image
from datetime import timedelta
from app.schemas.workflow.context import WorkflowContext
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.book import BookRecord
from app.workflows.workflow_services import WorkflowServices
from app.schemas.workflow.image import BookImage, BookImagesClassificationList
from app.schemas.workflow.state import ProcessState
from .image_utils import preprocess_image, create_thumbnail
from .upload import upload_image_to_storage
from .classify_pages import classify_images, assign_page_types
from .physical_description import extract_physical_description
from typing import Optional

logger = logging.getLogger(__name__)


def get_last_numbered_page_name(page_types: list[BookImage]) -> Optional[int]:
    from app.schemas.workflow.image import PageType

    for page in page_types:
        if page.page_type == PageType.END_PAGE:
            return page.image_id
    return None


async def upload_thumbnail(
    image: Image.Image, book_id: int, image_id: int, services: WorkflowServices
):
    image = image.convert("RGB")
    thumb = create_thumbnail(image)
    img_id = str(image_id)
    await upload_image_to_storage(
        services,
        book_id,
        thumb,
        img_id,
        "thumbnails",
    )


async def upload_processed_image(
    image: Image.Image, book_id: int, image_id: int, services: WorkflowServices
):
    image = image.convert("RGB")
    img_id = str(image_id)
    await upload_image_to_storage(
        services,
        book_id,
        image,
        img_id,
        "processed",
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
        images_bucket_name = os.getenv("MINIO_BUCKET_NAME", "images")

        db_images = await services.image_service.get_images_by_book_id(input.book_id)
        raw_image_names = services.storage.list_book_images(
            images_bucket_name, input.book_id, "raw"
        )
        images = [services.storage.download_image(key) for key in raw_image_names]

        logger.info(f"Book {input.book_id} has {len(images)} images")

        processed = []
        for i, image in enumerate(images):
            if not image:
                logger.warning(f"Image {i} for book {input.book_id} is empty, skipping")
                continue
            processed_img = preprocess_image(image)
            await upload_processed_image(
                processed_img, input.book_id, db_images[i].image_id, services
            )
            await upload_thumbnail(
                processed_img, input.book_id, db_images[i].image_id, services
            )
            processed.append(processed_img)

        # Use DB image IDs for classification
        image_ids = [img.image_id for img in db_images]

        try:
            image_classification = classify_images(
                processed, services.llm_api, services.vision_model
            )
            page_types = assign_page_types(image_ids, image_classification)

        except Exception as e:
            logger.error(f"Error classifying images for book {input.book_id}: {e}")
            page_types = assign_page_types(
                image_ids,
                BookImagesClassificationList(
                    image_classification=["Unknown"] * len(processed)
                ),
            )

        last_numbered_page = get_last_numbered_page_name(page_types)
        physical_description = None
        if last_numbered_page is not None:
            last_numbered_page_index = image_ids.index(last_numbered_page)
            last_page_image = processed[last_numbered_page_index]
            physical_description = extract_physical_description(
                last_page_image, services.llm_api, services.vision_model
            )
        workflow_ctx = WorkflowContext(
            book_id=input.book_id,
            images=page_types,
            physical_description=physical_description,
            raw_ocr_text="",
            raw_extracted_bibliography=BibliographyRecord(),
            fields=dict(),
        )

        await services.db_book_service.update_book_process_state(
            input.book_id, ProcessState.IN_PROGRESS
        )

        images_data = [
            (
                page_type_data.image_id,
                str(page_type_data.page_type) if page_type_data.page_type else None,
            )
            for page_type_data in page_types
        ]
        await services.image_service.update_book_images_classification(
            input.book_id, images_data
        )

        logger.info(f"Book {input.book_id} processed {len(processed)} images")
        return workflow_ctx

    return preprocess_images
