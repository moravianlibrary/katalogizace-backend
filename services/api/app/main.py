import io

from fastapi import FastAPI, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from minio import Minio
from minio.error import S3Error
import os
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


client = Minio(
    os.getenv("MINIO_ENDPOINT"),
    access_key=os.getenv("MINIO_ACCESS_KEY"),
    secret_key=os.getenv("MINIO_SECRET_KEY"),
    secure=True,
    cert_check=False,  # Disable SSL certificate verification
)

app = FastAPI()

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def upload_image(bucket_name, object_name, data, length: int):
    try:
        if not client.bucket_exists(bucket_name):
            client.make_bucket(bucket_name)
            print(f"created bucket: {bucket_name}")
        result = client.put_object(
            bucket_name,
            object_name,
            data=data,
            length=length,
            content_type="image/jpeg",
        )
        print(result)
    except S3Error as e:
        print(f"Error uploading {e}")


@app.get("/")
def hell():
    return {"message": "Hello, World!"}


@app.post("/upload-images")
async def receive_images(image_files: list[UploadFile]):
    """
    Endpoint to receive a list of image files.
    """
    images = []
    for image_file in image_files:
        content: bytes = await image_file.read()
        image_stream = io.BytesIO(content)
        upload_image("images", image_file.filename, image_stream, len(content))
        images.append({"filename": image_file.filename})

    return {"images": images}
