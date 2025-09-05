from hatchet_sdk import Context
from shared.workflows.models import ImageProcessingInput
import cv2
import io
import numpy as np
from PIL import Image
import logging
from datetime import timedelta

logger = logging.getLogger(__name__)


def preprocess_image(image):
    gray = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2GRAY)
    gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    kernel = np.ones((1, 1), np.uint8)
    gray = cv2.dilate(gray, kernel, iterations=1)
    return Image.fromarray(gray)


def register(workflow, services):
    @workflow.task(execution_timeout=timedelta(minutes=2))
    def preprocess_images(input: ImageProcessingInput, ctx: Context) -> dict:
        raw_image_names = services.storage.list_book_images(
            "images", input.storage_book_uuid, "raw"
        )
        images = [
            services.storage.download_image("images", key) for key in raw_image_names
        ]

        print(len(images))
        logger.info(f"Book {input.storage_book_uuid} has {len(images)} images")
        processed = []
        for i, image in enumerate(images):
            image = image.convert("RGB")
            processed_img = preprocess_image(image)
            processed.append(processed_img)

            arr = np.ascontiguousarray(np.array(processed_img))
            ok, buf = cv2.imencode(".jpg", arr)
            if not ok:
                raise RuntimeError("Failed to encode image")
            byte_io = io.BytesIO(buf.tobytes())
            services.storage.upload_image(
                "images",
                input.storage_book_uuid,
                raw_image_names[i].split("/")[-1].replace(".jpg", ""),
                "processed",
                byte_io,
                len(byte_io.getvalue()),
            )

        print(len(processed))

        logger.info(f"Book {input.storage_book_uuid} processed {len(processed)} images")
        return {"processed_count": len(processed)}

    return preprocess_images
