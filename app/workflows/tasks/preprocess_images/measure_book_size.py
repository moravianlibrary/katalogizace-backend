import pickle
from pathlib import Path
from typing import Sequence, TypeAlias

import cv2
import imutils
import numpy as np
from cv2.typing import MatLike
from imutils import perspective
from numpy import typing as npt
from scipy.spatial.distance import euclidean
from PIL import Image

TAG_SIZE_CM = 3.2
CALIBRATION_FILE = "camera-calibration/output/calibration_data.pkl"

ImageArray: TypeAlias = MatLike
FloatArray: TypeAlias = npt.NDArray[np.float32]
ContourArray: TypeAlias = MatLike
CameraMatrix: TypeAlias = MatLike
DistCoeffs: TypeAlias = MatLike
HomographyMatrix: TypeAlias = MatLike
TagCorners: TypeAlias = Sequence[MatLike]
TagIds: TypeAlias = MatLike | None
DetectedSize: TypeAlias = tuple[float, float]
CropOffset: TypeAlias = tuple[int, int]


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
    v = float(np.median(gray))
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


def visualize_measurement(
    image: ImageArray, box_pts: FloatArray, width_cm: float, height_cm: float
) -> None:
    cv2.drawContours(image, [box_pts.astype("int")], -1, (0, 255, 0), 2)

    mid_x = int((box_pts[0][0] + box_pts[2][0]) / 2)
    mid_y = int((box_pts[0][1] + box_pts[2][1]) / 2)

    text = f"{width_cm:.1f}cm x {height_cm:.1f}cm"
    cv2.putText(
        image,
        text,
        (mid_x - 60, mid_y - 900),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.8,
        (0, 0, 255),
        3,
    )

    print(f"Book Detected: {width_cm:.2f}cm x {height_cm:.2f}cm")


def measure_book_size(
    book_cnt: ContourArray,
    h_matrix: HomographyMatrix,
    image: ImageArray,
    visualize: bool = False,
) -> DetectedSize:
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

    if visualize:
        visualize_measurement(image, box_pts, width_cm, height_cm)

    return width_cm, height_cm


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


def pil_image_to_opencv(pil_image: Image.Image) -> np.ndarray:
    opencv_image = np.array(pil_image)
    # Convert RGB to BGR
    opencv_image = opencv_image[:, :, ::-1].copy()
    return opencv_image


def measure_size(
    pil_image: Image.Image,
) -> DetectedSize | None:
    image = pil_image_to_opencv(pil_image)
    if image is None or not image.any():
        return None
    image = rotate_image(image)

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

    width_cm, height_cm = measure_book_size(book_cnt, h_matrix, roi)

    return width_cm, height_cm
