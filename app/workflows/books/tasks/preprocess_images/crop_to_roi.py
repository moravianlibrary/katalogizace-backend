import cv2
import numpy as np
from cv2.typing import MatLike
from typing import TypeAlias
from app.workflows.books.tasks.preprocess_images.image_utils import (
    find_contours,
    order_points,
    pil_image_to_opencv,
    opencv_image_to_pil,
)
from PIL import Image

ImageArray: TypeAlias = MatLike


def crop_to_roi(
    pil_image: Image.Image, min_book_area_ratio: float = 0.2
) -> Image.Image:
    image = pil_image_to_opencv(pil_image)

    if image is None:
        return pil_image
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    cnts = find_contours(gray, 0.02)

    if not cnts:
        return pil_image

    book_cnt = max(cnts, key=cv2.contourArea)
    h, w = gray.shape[:2]
    image_area = float(h * w)

    if image_area == 0:
        return pil_image
    if (cv2.contourArea(book_cnt) / image_area) < min_book_area_ratio:
        return pil_image

    box = cv2.minAreaRect(book_cnt)

    box_pts = cv2.boxPoints(box)
    box_pts = np.array(box_pts, dtype="float32")
    rect = order_points(box_pts)
    # visualize the rect
    # visualized = image.copy()
    # cv2.polylines(
    #     visualized, [rect.astype(int)], isClosed=True, color=(0, 255, 0), thickness=2
    # )
    # visualized_pil = opencv_image_to_pil(visualized)
    # visualized_pil.show(title="Detected ROI")

    (tl, tr, br, bl) = rect
    width_a = np.linalg.norm(br - bl)
    width_b = np.linalg.norm(tr - tl)
    max_width = int(max(width_a, width_b))

    height_a = np.linalg.norm(tr - br)
    height_b = np.linalg.norm(tl - bl)
    max_height = int(max(height_a, height_b))

    if max_width <= 0 or max_height <= 0:
        return pil_image

    dst = np.array(
        [
            [0, 0],
            [max_width - 1, 0],
            [max_width - 1, max_height - 1],
            [0, max_height - 1],
        ],
        dtype="float32",
    )

    matrix = cv2.getPerspectiveTransform(rect, dst)
    warped = cv2.warpPerspective(image, matrix, (max_width, max_height))
    pil_warped = opencv_image_to_pil(warped)
    return pil_warped
