import cv2
import io
import numpy as np
from PIL import Image
import logging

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
    """
    Converts a PIL Image to a BytesIO object in JPEG format.
    """
    arr = np.ascontiguousarray(np.array(image))
    # Convert RGB to BGR for OpenCV ==> without it the colors are wrong
    if len(arr.shape) == 3 and arr.shape[2] == 3:
        arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    ok, buf = cv2.imencode(".jpg", arr)
    if not ok:
        raise RuntimeError("Failed to encode image")
    byte_io = io.BytesIO(buf.tobytes())
    return byte_io
