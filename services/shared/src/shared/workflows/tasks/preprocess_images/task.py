from hatchet_sdk import Context
import cv2
import io
import numpy as np
from PIL import Image
import logging
from datetime import timedelta
from shared.models.pipelineModels import WorkflowContext
from shared.models.assign_bib_info import BibliographyRecord
from shared.models.schemas import BookRecord
from shared.workflows.services import Services
from shared.models.schemas import TaskState

logger = logging.getLogger(__name__)


def preprocess_image(image: Image.Image) -> Image.Image:
    """
    Preprocesses the image for better OCR
    1. Convert to grayscale
    2. Apply binary thresholding
    3. Dilate the image to enhance features

    Args:
        image (PIL.Image): Input image to preprocess
    Returns:
        PIL.Image: Preprocessed image
    """
    gray = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2GRAY)
    gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    kernel = np.ones((1, 1), np.uint8)
    gray = cv2.dilate(gray, kernel, iterations=1)
    return Image.fromarray(gray)


def register(workflow, services: Services):
    @workflow.task(execution_timeout=timedelta(minutes=2))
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
            processed.append(processed_img)

            arr = np.ascontiguousarray(np.array(processed_img))
            ok, buf = cv2.imencode(".jpg", arr)
            if not ok:
                raise RuntimeError("Failed to encode image")
            byte_io = io.BytesIO(buf.tobytes())
            try:
                services.storage.upload_image(
                    "images",
                    input.book_id,
                    raw_image_names[i].split("/")[-1].replace(".jpg", ""),
                    "processed",
                    byte_io,
                    len(byte_io.getvalue()),
                )
            except Exception as e:
                logger.error(
                    f"Error uploading processed image for book {input.book_id}: {e}"
                )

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
