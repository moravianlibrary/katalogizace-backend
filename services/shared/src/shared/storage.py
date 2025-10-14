import boto3
from typing import Optional
import io
import uuid
from botocore.exceptions import ClientError
from PIL import Image
import logging

logger = logging.getLogger(__name__)


class MinIOClient:
    def __init__(self, endpoint_url, access_key, secret_key):
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-west-2",
            verify=False,
        )

    def _ensure_bucket_exists(self, bucket_name: str):
        try:
            self.client.head_bucket(Bucket=bucket_name)
        except ClientError as e:
            error_code = int(e.response["Error"]["Code"])
            if error_code == 404:
                self.client.create_bucket(Bucket=bucket_name)
                print(f"Created bucket: {bucket_name}")
            else:
                raise e

    def upload_image(
        self,
        bucket_name: str,
        book_id: str,
        image_id: str,
        image_prefix: str | None,
        data: io.BytesIO,
        length: int,
    ):
        try:
            self._ensure_bucket_exists(bucket_name)
            data.seek(0)

            if image_prefix:
                object_name = f"{book_id}/{image_prefix}/{image_id}.jpg"
            else:
                object_name = f"{book_id}/{image_id}.jpg"

            result = self.client.upload_fileobj(
                data, bucket_name, object_name, ExtraArgs={"ContentType": "image/jpeg"}
            )

            logger.info(f"Successfully uploaded {object_name} to {bucket_name}")
            return image_id

        except ClientError as e:
            logger.error(f"Error uploading {image_id} for book {book_id}: {e}")
            raise e

    def upload_text_file(
        self,
        bucket_name: str,
        book_id: str,
        file_name: str,
        data: str,
        file_prefix: str | None = None,
    ):
        try:
            self._ensure_bucket_exists(bucket_name)

            if file_prefix:
                object_name = f"{book_id}/{file_prefix}/{file_name}"
            else:
                object_name = f"{book_id}/{file_name}"

            result = self.client.put_object(
                Bucket=bucket_name,
                Key=object_name,
                Body=data.encode("utf-8"),
                ContentType="text/plain",
            )

            print(f"Successfully uploaded {object_name} to {bucket_name}")
            return object_name

        except ClientError as e:
            print(f"Error uploading {file_name} for book id: {book_id}: {e}")
            raise e

    def list_book_images(
        self, bucket_name: str, book_id: str, prefix: str
    ) -> list[str]:
        prefix = f"{book_id}/{prefix}/"
        response = self.client.list_objects_v2(Bucket=bucket_name, Prefix=prefix)
        return [item["Key"] for item in response.get("Contents", [])]

    def list_books(self, bucket_name: str) -> list[str]:
        response = self.client.list_objects_v2(Bucket=bucket_name)
        return [item["Key"].split("/")[0] for item in response.get("Contents", [])]

    def download_file(self, bucket: str, key: str) -> Optional[bytes]:
        try:
            response = self.client.get_object(Bucket=bucket, Key=key)
            return response["Body"].read()
        except Exception as e:
            print(f"download failed: {e}")
            return None

    def download_image(self, bucket: str, key: str) -> Optional[Image.Image]:
        img_bytes = self.download_file(bucket, key)
        return self.load_image_from_bytes(img_bytes)

    def create_uuid(self) -> str:
        return str(uuid.uuid4())

    def load_image_from_bytes(self, data: Optional[bytes]) -> Optional[Image.Image]:
        if data is None:
            return None
        try:
            return Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as e:
            print(f"could not load image: {e}")
            return None
