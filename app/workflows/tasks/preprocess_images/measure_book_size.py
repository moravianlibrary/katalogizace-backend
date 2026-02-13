from typing import Sequence, TypeAlias

import cv2
import numpy as np
from cv2.typing import MatLike
from imutils import perspective
from numpy import typing as npt
from scipy.spatial.distance import euclidean
from PIL import Image

from .image_utils import (
    detect_apriltag,
    find_contours,
    pil_image_to_opencv,
    opencv_image_to_pil,
)
import logging

logger = logging.getLogger(__name__)

TAG_SIZE_CM = 3.2
CALIBRATION_FILE = "camera-calibration/output/calibration_data.pkl"

ImageArray: TypeAlias = MatLike
FloatArray: TypeAlias = npt.NDArray[np.float32]
ContourArray: TypeAlias = MatLike
HomographyMatrix: TypeAlias = MatLike
TagCorners: TypeAlias = Sequence[MatLike]
TagIds: TypeAlias = MatLike | None
DetectedSize: TypeAlias = tuple[float, float]
DetectedMeasurement: TypeAlias = tuple[float, float, ImageArray]
DetectedMeasurementOut: TypeAlias = tuple[float, float, Image.Image]
CropOffset: TypeAlias = tuple[int, int]


def visualize_measurement(
    image: ImageArray, box_pts: FloatArray, width_cm: float, height_cm: float
) -> ImageArray:
    annotated = image.copy()
    cv2.drawContours(annotated, [box_pts.astype("int")], -1, (0, 255, 0), 2)

    mid_x = int((box_pts[0][0] + box_pts[2][0]) / 2)
    mid_y = int((box_pts[0][1] + box_pts[2][1]) / 2)

    text = f"{width_cm:.1f}cm x {height_cm:.1f}cm"
    cv2.putText(
        annotated,
        text,
        (mid_x - 180, mid_y),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.4,
        (0, 0, 255),
        3,
    )

    print(f"Book Detected: {width_cm:.2f}cm x {height_cm:.2f}cm")
    return annotated


def measure_book_size(
    book_cnt: ContourArray,
    h_matrix: HomographyMatrix,
    image: ImageArray,
) -> DetectedMeasurement:
    box = cv2.minAreaRect(book_cnt)

    box_pts = cv2.boxPoints(box)
    box_pts = np.array(box_pts, dtype="float32")
    box_pts = perspective.order_points(box_pts)

    box_pts_reshaped = box_pts.reshape(-1, 1, 2)

    real_world_pts = cv2.perspectiveTransform(box_pts_reshaped, h_matrix)

    real_world_pts = real_world_pts.reshape(4, 2)
    (tl, tr, br, bl) = real_world_pts

    width_cm = (euclidean(tl, tr) + euclidean(bl, br)) / 2
    height_cm = (euclidean(tr, br) + euclidean(tl, bl)) / 2

    annotated = visualize_measurement(image, box_pts, width_cm, height_cm)

    return width_cm, height_cm, annotated


def calculate_homography(
    all_corners: TagCorners, image: ImageArray, ids: TagIds
) -> HomographyMatrix | None:
    cv2.aruco.drawDetectedMarkers(image, all_corners, ids)

    tag_corners = all_corners[0][0]

    pts_dst = np.array(
        [[0, 0], [TAG_SIZE_CM, 0], [TAG_SIZE_CM, TAG_SIZE_CM], [0, TAG_SIZE_CM]],
        dtype=np.float32,
    )

    pts_src = tag_corners

    h_matrix, _status = cv2.findHomography(pts_src, pts_dst)
    return h_matrix


def rotate_image(image: ImageArray) -> ImageArray:
    return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)


def tag_px_per_cm(corners: TagCorners, tag_size_cm: float) -> float:
    pts = np.asarray(corners[0][0], dtype=np.float32)
    # average of two adjacent edges
    e1 = np.linalg.norm(pts[0] - pts[1])
    e2 = np.linalg.norm(pts[1] - pts[2])
    return float(0.5 * (e1 + e2) / tag_size_cm)


def crop_around_tag_cm(
    image: ImageArray,
    corners: TagCorners,
    px_per_cm: float,
    half_w_cm: float = 25,
    half_h_cm: float = 35,
) -> tuple[ImageArray, CropOffset]:
    pts = np.asarray(corners[0][0], dtype=np.float32)
    cx, cy = pts.mean(axis=0)

    half_w_px = int(round(half_w_cm * px_per_cm))
    half_h_px = int(round(half_h_cm * px_per_cm))

    h, w = image.shape[:2]
    x0 = max(0, int(cx - half_w_px))
    x1 = min(w, int(cx + half_w_px))
    y0 = max(0, int(cy - half_h_px))
    y1 = min(h, int(cy + half_h_px))

    return image[y0:y1, x0:x1], (x0, y0)


def measure_size(
    pil_image: Image.Image,
) -> DetectedMeasurementOut | None:
    image = pil_image_to_opencv(pil_image)
    if image is None or not image.any():
        return None
    # image = rotate_image(image)

    # image = get_undistorted_image(image, mtx, dist)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    corners, ids, _ = detect_apriltag(gray)
    if not corners:
        return None

    px_per_cm = tag_px_per_cm(corners, TAG_SIZE_CM)

    roi_gray, _ = crop_around_tag_cm(gray, corners, px_per_cm, 25, 25)
    roi, _ = crop_around_tag_cm(image, corners, px_per_cm, 25, 25)

    cnts = find_contours(roi_gray, 0.02)
    if not cnts:
        return None

    book_cnt = max(cnts, key=cv2.contourArea)

    h_matrix = calculate_homography(corners, image, ids)
    if h_matrix is None:
        return None

    width_cm, height_cm, annotated = measure_book_size(book_cnt, h_matrix, roi)

    logger.info(
        f"Book size measurement: width: {width_cm} cm   |  height: {height_cm} cm"
    )

    annotated_pil = opencv_image_to_pil(annotated)

    return width_cm, height_cm, annotated_pil
