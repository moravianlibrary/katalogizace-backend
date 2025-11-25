from hatchet_sdk import Context
import logging
from datetime import timedelta
from shared.models.workflow.context import WorkflowContext
from shared.models.domain.bibliography_extraction import BibliographyRecord
from shared.models.domain.book import BookRecord
from shared.models.workflow.image import BookImage, BookImagesClassificationList
from shared.workflows.services import Services
from shared.models.workflow.state import TaskState
from .image_utils import preprocess_image, create_thumbnail
from .upload import upload_image_to_storage
from .classify_pages import classify_images, assign_page_types
from .physical_description import extract_physical_description
from typing import Optional
from pathlib import Path

logger = logging.getLogger(__name__)


def get_last_numbered_page_name(page_types: list[BookImage]) -> Optional[str]:
    for page in page_types:
        if page.page_type == "EndPage":
            return page.image_id
    return None


def register(workflow, services: Services):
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
        raw_image_names = services.storage.list_book_images(
            "images", input.book_id, "raw"
        )
        images = [
            services.storage.download_image("images", key) for key in raw_image_names
        ]

        logger.info(f"Book {input.book_id} has {len(images)} images")
        processed = []
        for i, image in enumerate(images):
            if not image:
                logger.warning(f"Image {i} for book {input.book_id} is empty, skipping")
                continue
            image = image.convert("RGB")
            processed_img = preprocess_image(image)
            thumb = create_thumbnail(image)
            img_id = Path(raw_image_names[i]).stem
            await upload_image_to_storage(
                services,
                input.book_id,
                input.images_bucket,
                processed_img,
                img_id,
                "processed",
            )
            await upload_image_to_storage(
                services,
                input.book_id,
                input.images_bucket,
                thumb,
                img_id,
                "thumbnails",
            )
            processed.append(processed_img)
        image_ids = [Path(image).stem for image in raw_image_names]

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
        if last_numbered_page:
            last_numbered_page_index = image_ids.index(last_numbered_page)
            last_page_image = processed[last_numbered_page_index]
            physical_description = extract_physical_description(
                last_page_image, services.llm_api, services.vision_model
            )
        workflow_ctx = WorkflowContext(
            book_id=input.book_id,
            images=page_types,
            library_sigla=input.library_sigla,
            physical_description=physical_description,
            raw_ocr_text="",
            raw_extracted_bibliography=BibliographyRecord(),
            fields=dict(),
        )

        # Update book state and save page type classifications
        await services.db_service.update_book_state(
            input.book_id, TaskState.IN_PROGRESS
        )
        await services.db_service.update_book_page_types(input.book_id, page_types)

        logger.info(f"Book {input.book_id} processed {len(processed)} images")
        return workflow_ctx

    return preprocess_images
