import io
import boto3
from botocore.exceptions import ClientError
from fastapi import FastAPI, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import os
import urllib3
from dotenv import load_dotenv

load_dotenv()

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

client = boto3.client(
    "s3",
    endpoint_url=os.getenv("MINIO_ENDPOINT"),
    aws_access_key_id=os.getenv("MINIO_ACCESS_KEY"),
    aws_secret_access_key=os.getenv("MINIO_SECRET_KEY"),
    verify=False,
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


def upload_image(bucket_name: str, object_name: str, data: io.BytesIO, length: int):
    try:
        try:
            client.head_bucket(Bucket=bucket_name)
        except ClientError as e:
            error_code = int(e.response["Error"]["Code"])
            if error_code == 404:
                client.create_bucket(Bucket=bucket_name)
                print(f"Created bucket: {bucket_name}")
            else:
                raise e

        data.seek(0)

        result = client.upload_fileobj(
            data, bucket_name, object_name, ExtraArgs={"ContentType": "image/jpeg"}
        )

        print(f"Successfully uploaded {object_name} to {bucket_name}")

    except ClientError as e:
        print(f"Error uploading {object_name}: {e}")
        raise e


@app.get("/")
def hello():
    return {"message": "Hello, World!!!"}


@app.post("/upload-images")
async def receive_images(image_files: list[UploadFile]):
    images = []
    for image_file in image_files:
        content: bytes = await image_file.read()
        image_stream = io.BytesIO(content)

        try:
            upload_image("images", image_file.filename, image_stream, len(content))
            images.append({"filename": image_file.filename, "status": "uploaded"})
        except ClientError as e:
            images.append(
                {"filename": image_file.filename, "status": "failed", "error": str(e)}
            )

    return {"images": images}
