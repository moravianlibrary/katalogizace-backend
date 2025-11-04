from hatchet_sdk import Context
import cv2
import io
import numpy as np
from PIL import Image
import logging
from datetime import timedelta
from shared.models.workflow.context import WorkflowContext
from shared.models.domain.bibliography_extraction import BibliographyRecord
from shared.models.domain.book import BookRecord
from shared.workflows.services import Services
from shared.models.workflow.state import TaskState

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


def create_thumbnail(
    image: Image.Image, size: tuple[int, int] = (200, 200)
) -> Image.Image:
    """
    Creates a thumbnail of the given image.

    Args:
        image (PIL.Image): Input image to create a thumbnail from.
        size (tuple): Desired size of the thumbnail.
    Returns:
        PIL.Image: Thumbnail image.
    """
    thumbnail = image.copy()
    thumbnail.thumbnail(size)
    return thumbnail


def get_image_bytes_io(image: Image.Image) -> io.BytesIO:
    arr = np.ascontiguousarray(np.array(image))
    # Convert RGB to BGR for OpenCV ==> without it the colors are wrong
    if len(arr.shape) == 3 and arr.shape[2] == 3:
        arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    ok, buf = cv2.imencode(".jpg", arr)
    if not ok:
        raise RuntimeError("Failed to encode image")
    byte_io = io.BytesIO(buf.tobytes())
    return byte_io


async def upload_image_to_storage(
    services: Services,
    book_id: str,
    image: Image.Image,
    image_name: str,
    folder: str,
):
    """
    Uploads an image to the storage service.

    Args:
        services (Services): The services object containing storage service.
        book_id (str): The ID of the book.
        image (PIL.Image): The image to upload.
        image_name (str): The name of the image file.
        folder (str): The folder in storage to upload the image to.
    """
    byte_io = get_image_bytes_io(image)
    try:
        services.storage.upload_image(
            "images",
            book_id,
            image_name,
            folder,
            byte_io,
            len(byte_io.getvalue()),
        )
    except Exception as e:
        logger.error(f"Error uploading image {image_name} for book {book_id}: {e}")
        await services.db_service.update_book_state(
            book_id, TaskState.FAILED, error_message=str(e)
        )
        raise e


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
