import cv2
import io
import logging
import pickle
from pathlib import Path
from typing import Sequence, TypeAlias

import imutils
import numpy as np
from cv2.typing import MatLike
from PIL import Image

logger = logging.getLogger(__name__)

ImageArray: TypeAlias = MatLike
CameraMatrix: TypeAlias = MatLike
DistCoeffs: TypeAlias = MatLike
TagCorners: TypeAlias = Sequence[MatLike]
TagIds: TypeAlias = MatLike | None


def order_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]

    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def preprocess_image(image: Image.Image) -> Image.Image:
    """
    Preprocesses the image for better extraction of bibliographic information.


    Args:
        image (PIL.Image): Input image to preprocess
    Returns:
        PIL.Image: Preprocessed image
    """
    rgb_image = image.convert("RGB")
    gray = cv2.cvtColor(np.array(rgb_image), cv2.COLOR_RGB2GRAY)

    height, width = gray.shape[:2]
    background_sigma = max(min(height, width) / 30, 10)
    background = cv2.GaussianBlur(gray, (0, 0), sigmaX=background_sigma)
    normalized = cv2.divide(gray, background, scale=255)

    low, high = np.percentile(normalized, (1, 99))
    if high > low:
        normalized = np.clip((normalized - low) * (255 / (high - low)), 0, 255).astype(
            np.uint8
        )

    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))
    enhanced = clahe.apply(normalized)

    blurred = cv2.GaussianBlur(enhanced, (0, 0), sigmaX=1.0)
    sharpened = cv2.addWeighted(enhanced, 1.5, blurred, -0.5, 0)
    return Image.fromarray(sharpened)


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


def load_calibration(path: str | Path) -> tuple[CameraMatrix, DistCoeffs]:
    with open(path, "rb") as f:
        data = pickle.load(f)
    return data["camera_matrix"], data["distortion_coefficients"]


def get_undistorted_image(
    image: ImageArray, mtx: CameraMatrix, dist: DistCoeffs
) -> ImageArray:
    h, w = image.shape[:2]
    newcameramtx, roi = cv2.getOptimalNewCameraMatrix(mtx, dist, (w, h), 1, (w, h))

    undistorted_img = cv2.undistort(image, mtx, dist, None, newcameramtx)

    x, y, w, h = roi
    undistorted_img = undistorted_img[y : y + h, x : x + w]
    return undistorted_img


def detect_apriltag(
    gray_img: ImageArray,
) -> tuple[TagCorners, TagIds, Sequence[MatLike]]:
    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36H11)
    parameters = cv2.aruco.DetectorParameters()
    detector = cv2.aruco.ArucoDetector(aruco_dict, parameters)
    corners, ids, rejected = detector.detectMarkers(gray_img)
    return corners, ids, rejected


def auto_canny(gray: ImageArray, sigma: float = 0.33) -> ImageArray:
    v = float(np.median(np.asarray(gray, dtype=np.float32)))
    lower = int(max(0, (1.0 - sigma) * v))
    upper = int(min(255, (1.0 + sigma) * v))
    return cv2.Canny(gray, lower, upper)


def find_contours(
    gray_image: ImageArray, min_area_ratio: float = 0.01
) -> list[MatLike]:
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray = clahe.apply(gray_image)
    h, w = gray.shape[:2]
    minimal_area = (h * w) * min_area_ratio

    blur = cv2.GaussianBlur(gray, (7, 7), 0)
    edged = auto_canny(blur)
    edged = cv2.morphologyEx(
        edged, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8), iterations=2
    )

    cnts = cv2.findContours(edged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cnts = imutils.grab_contours(cnts)
    cnts = [c for c in cnts if cv2.contourArea(c) > minimal_area]
    return cnts


def pil_image_to_opencv(pil_image: Image.Image) -> np.ndarray:
    opencv_image = np.array(pil_image)
    # Convert RGB to BGR
    opencv_image = opencv_image[:, :, ::-1].copy()
    return opencv_image


def opencv_image_to_pil(opencv_image: ImageArray) -> Image.Image:
    arr = np.asarray(opencv_image)
    if arr.ndim == 2:
        return Image.fromarray(arr)
    if arr.shape[2] == 3:
        rgb = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)
    if arr.shape[2] == 4:
        rgba = cv2.cvtColor(arr, cv2.COLOR_BGRA2RGBA)
        return Image.fromarray(rgba)
    return Image.fromarray(arr)


if __name__ == "__main__":
    img_path = Path("data/entwicklung/02.jpg")
    image = Image.open(img_path)
    preprocessed_image = preprocess_image(image)
    preprocessed_image.save(img_path.parent / f"{img_path.stem}_preprocessed.jpg")
