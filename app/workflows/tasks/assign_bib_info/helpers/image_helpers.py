import logging
from PIL.Image import Image
from app.utils import encode_image
from app.object_storage.S3Client import S3Client

logger = logging.getLogger(__name__)


def get_images_for_extraction(images: list[Image]):
    """
    Helper function to encode images for LLM processing. It takes a list of PIL Image objects, encodes them to base64 strings, and returns the list of encoded images.
    Args:
        images: List of PIL Image objects to be encoded.
    Returns:
        List of base64-encoded image strings.
    """
    base64_images = [encode_image(image) for image in images if image is not None]
    logger.info(f"Encoded {len(base64_images)} images for LLM processing")
    return base64_images


def download_images(storage_client: S3Client, image_names: list[str]) -> list[Image]:
    """
    Helper function to download images from s3 storage. It takes a list of image names, downloads them using the provided s3 client, and returns a list of PIL Image objects.
    Args:
        storage_client: S3Client instance for downloading images.
        image_names: List of image names to download.
    Returns:
        List of PIL Image objects.
    """
    images = []
    for image_name in image_names:
        image = storage_client.download_image(image_name)
        if image is not None:
            images.append(image)
    return images
