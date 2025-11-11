from hatchet_sdk import Context
import logging
from datetime import timedelta
from shared.models.workflow.context import WorkflowContext
from shared.models.domain.bibliography_extraction import BibliographyRecord
from shared.models.domain.book import BookRecord
from shared.workflows.services import Services
from shared.models.workflow.state import TaskState
from .image_utils import preprocess_image, create_thumbnail
from .upload import upload_image_to_storage

logger = logging.getLogger(__name__)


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
            img_id = raw_image_names[i].split("/")[-1].replace(".jpg", "")
            await upload_image_to_storage(
                services, input.book_id, processed_img, img_id, "processed"
            )
            await upload_image_to_storage(
                services, input.book_id, thumb, img_id, "thumbnails"
            )
            processed.append(processed_img)

        workflow_ctx = WorkflowContext(
            book_id=input.book_id,
            image_refs=[
                f"images/{input.book_id}/processed/{raw_image_names[i].split('/')[-1]}"
                for i in range(len(raw_image_names))
            ],
            raw_ocr_text="",
            raw_extracted_bibliography=BibliographyRecord(),
            fields=dict(),
        )

        await services.db_service.update_book_state(
            input.book_id, TaskState.IN_PROGRESS
        )

        logger.info(f"Book {input.book_id} processed {len(processed)} images")
        return workflow_ctx

    return preprocess_images
