import logging
from PIL.Image import Image
from app.utils import encode_image
from app.minio_storage.MinIOClient import MinIOClient

logger = logging.getLogger(__name__)


def get_images_for_extraction(images: list[Image]):
    base64_images = [encode_image(image) for image in images if image is not None]
    logger.info(f"Encoded {len(base64_images)} images for LLM processing")
    return base64_images


def download_images(
    storage_client: MinIOClient, image_names: list[str], bucket: str = "images"
) -> list[Image]:
    images = []
    for image_name in image_names:
        image = storage_client.download_image(bucket, image_name)
        if image is not None:
            images.append(image)
    return images
