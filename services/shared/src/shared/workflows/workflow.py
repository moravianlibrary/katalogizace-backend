from hatchet_sdk import Context, Hatchet
import os
from .models import ImageProcessingInput, EmptyModel
from shared import MinIOClient
import cv2
import numpy as np

import time

hatchet = Hatchet()

hatchet.config.host_port = os.environ["HATCHET_CLIENT_HOST"]

storage_client = MinIOClient(
    endpoint_url=os.getenv("MINIO_ENDPOINT"),
    access_key=os.getenv("MINIO_ACCESS_KEY"),
    secret_key=os.getenv("MINIO_SECRET_KEY"),
)


simple_workflow = hatchet.workflow(name="SimpleWorkflowDAG")


@simple_workflow.task()
def preprocess_images(input: ImageProcessingInput, ctx: Context) -> dict:
    raw_image_names = storage_client.list_book_images(
        "images", input.storage_book_uuid, "raw"
    )
    images = [storage_client.download_image("images", key) for key in raw_image_names]

    print(len(images))
    processed = []
    for i, image in enumerate(images):
        img = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(img)
        _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        processed.append(bw)
        # storage_client.upload_image("images", input.storage_book_uuid, raw_image_names[i].split("/")[-1].replace(".jpg", ""), "processed")

    print(len(processed))
    return {"result": bw}


@simple_workflow.task(parents=[preprocess_images])
def extract_OCR(input: EmptyModel, ctx: Context) -> dict:
    time.sleep(20)
    return {"result": "OCR extraction completed"}


@simple_workflow.task(parents=[extract_OCR])
def assign_bib_info(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "Bib extraction completed"}


@simple_workflow.task(parents=[assign_bib_info])
def query_catalogues(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "catalogue query completed"}


@simple_workflow.task(parents=[query_catalogues])
def disambiguate(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "disambiguation completed"}


@simple_workflow.task(parents=[disambiguate])
def postprocessing(input: EmptyModel, ctx: Context) -> dict:
    return {"result": "workflow completed"}
