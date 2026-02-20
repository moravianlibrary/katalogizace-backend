from PIL import Image
import logging
import asyncio
from app.schemas.workflow.state import ProcessState
from app.workflows.workflow_services import WorkflowServices
from .image_utils import get_image_bytes_io

logger = logging.getLogger(__name__)


async def upload_image_to_storage(
    services: WorkflowServices,
    book_service,
    book_id: int,
    image: Image.Image,
    image_name: str,
    folder: str,
):
    """
    Uploads an image to the storage service.

    Args:
        services (WorkflowServices): The services object containing storage service.
        book_service: BookService instance for DB updates.
        book_id (int): The ID of the book.
        image (PIL.Image): The image to upload.
        image_name (str): The name of the image file.
        folder (str): The folder in storage to upload the image to.
    """
    byte_io = get_image_bytes_io(image)
    try:
        await asyncio.to_thread(
            services.storage.upload_image,
            book_id,
            image_name,
            folder,
            byte_io,
            len(byte_io.getvalue()),
        )
    except Exception as e:
        logger.error(f"Error uploading image {image_name} for book {book_id}: {e}")
        await book_service.update_book_process_state(
            book_id, ProcessState.FAILED, error_message=str(e)
        )
        raise
