import io
from botocore.exceptions import ClientError
from fastapi import UploadFile, Path, Depends, FastAPI
from typing import Annotated
from fastapi.middleware.cors import CORSMiddleware

from .deps import get_db, lifespan
from shared.db.schemas import BookRecord, TaskState
import urllib3
from dotenv import load_dotenv
from shared import MinIOClient


import os

from shared.workflows import digitization_workflow

load_dotenv("../../.env_local")
# print(os.environ)


urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

client = MinIOClient(
    endpoint_url=os.getenv("MINIO_ENDPOINT"),
    access_key=os.getenv("MINIO_ACCESS_KEY"),
    secret_key=os.getenv("MINIO_SECRET_KEY"),
)


origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def helloo():
    return {"message": "Hello, World!!!"}


@app.get("/books")
async def get_books():
    return client.list_books("images")


@app.get("/books/{book_id}")
async def get_book_images(
    book_id: Annotated[
        str, Path(title="The uuid of the book for which we want to list the images")
    ],
):
    return client.list_book_images("images", book_id, "raw")


async def upload_image(image_file: UploadFile, book_uuid: str) -> dict:
    content: bytes = await image_file.read()
    image_stream = io.BytesIO(content)
    image_uuid = client.create_uuid()
    try:
        image_name = client.upload_image(
            "images", book_uuid, image_uuid, "raw", image_stream, len(content)
        )
        return {"filename": image_name, "status": "uploaded"}
    except ClientError as e:
        return {"filename": image_file.filename, "status": "failed", "error": str(e)}


@app.post("/upload-images")
async def receive_images(image_files: list[UploadFile], db=Depends(get_db)):
    book_uuid = client.create_uuid()
    # 1. Create a new BookRecord
    book = BookRecord(
        id=book_uuid,
    )
    # 2. Upload each image and collect their IDs
    for image_file in image_files:
        upload_result = await upload_image(image_file, book_uuid)
        if upload_result["status"] == "uploaded":
            book.image_ids.append(upload_result["filename"])

    # 3. Save the record into db
    result = await db.book_records.insert_one(book.model_dump())

    # 4. Start the digitization workflow
    workflow_ref = digitization_workflow.run_no_wait(
        book
    )

    book.hatchet_workflow_id = str(workflow_ref.workflow_run_id)
    book.state = TaskState.scheduled

    # 5. update the record with workflow id and new state
    await db.book_records.update_one(
        {"_id": book_uuid},
        {"$set": {"hatchet_workflow_id": book.hatchet_workflow_id, "state": book.state}},
    )

    return book.model_dump()
