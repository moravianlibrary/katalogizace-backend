import boto3
from typing import Optional
import io
from botocore.exceptions import ClientError
from PIL import Image
import logging
from botocore.client import Config

logger = logging.getLogger(__name__)


class S3Client:
    def __init__(self, endpoint_url, access_key, secret_key, bucket_name):
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4"),
            region_name="us-west-2",
            verify=False,
        )
        self.bucket_name = bucket_name

    def _ensure_bucket_exists(self, bucket_name: str):
        try:
            self.client.head_bucket(Bucket=bucket_name)
        except ClientError as e:
            error_code = int(e.response["Error"]["Code"])
            if error_code == 404:
                self.client.create_bucket(Bucket=bucket_name)
            else:
                raise e

    def upload_image(
        self,
        book_id: int,
        image_id: str,
        image_prefix: str | None,
        data: io.BytesIO,
        length: int,
    ):
        try:
            self._ensure_bucket_exists(self.bucket_name)
            data.seek(0)

            if image_prefix:
                object_name = f"{book_id}/{image_prefix}/{image_id}.jpg"
            else:
                object_name = f"{book_id}/{image_id}.jpg"

            _ = self.client.upload_fileobj(
                data,
                self.bucket_name,
                object_name,
                ExtraArgs={"ContentType": "image/jpeg"},
            )

            logger.info(f"Successfully uploaded {object_name} to {self.bucket_name}")
            return image_id

        except ClientError as e:
            logger.error(f"Error uploading {image_id} for book {book_id}: {e}")
            raise e
    
    def upload_pdf(
        self,
        book_id: int,
        data: io.BytesIO,
        length: int,
        pdf_name: str = "article",
    ):
        try:
            self._ensure_bucket_exists(self.bucket_name)
            data.seek(0)

            object_name = f"{book_id}/{pdf_name}.pdf"

            _ = self.client.upload_fileobj(
                data,
                self.bucket_name,
                object_name,
                ExtraArgs={"ContentType": "application/pdf"},
            )

            logger.info(f"Successfully uploaded {object_name} to {self.bucket_name}")
            return object_name

        except ClientError as e:
            logger.error(f"Error uploading PDF for book {book_id}: {e}")
            raise e

    def upload_text_file(
        self,
        book_id: int,
        file_name: str,
        data: str,
        file_prefix: str | None = None,
    ):
        try:
            self._ensure_bucket_exists(self.bucket_name)

            if file_prefix:
                object_name = f"{book_id}/{file_prefix}/{file_name}"
            else:
                object_name = f"{book_id}/{file_name}"

            _ = self.client.put_object(
                Bucket=self.bucket_name,
                Key=object_name,
                Body=data.encode("utf-8"),
                ContentType="text/plain",
            )

            return object_name

        except ClientError as e:
            raise e

    def object_exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise

    def list_book_images(
        self, bucket_name: str, book_id: int, prefix: str
    ) -> list[str]:
        prefix = f"{book_id}/{prefix}/"
        response = self.client.list_objects_v2(Bucket=bucket_name, Prefix=prefix)
        return [item["Key"] for item in response.get("Contents", [])]

    def list_books(self, bucket_name: str) -> list[str]:
        response = self.client.list_objects_v2(Bucket=bucket_name)
        return [item["Key"].split("/")[0] for item in response.get("Contents", [])]

    def download_file(self, key: str) -> Optional[bytes]:
        try:
            response = self.client.get_object(Bucket=self.bucket_name, Key=key)
            return response["Body"].read()
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code in {"NoSuchKey", "404", "NotFound"}:
                logger.warning(
                    f"Object not found during download: {key} in bucket {self.bucket_name}"
                )
                return None
            logger.error(
                f"Failed to download object {key} from bucket {self.bucket_name}: {e}"
            )
            raise

    def download_image(self, key: str) -> Optional[Image.Image]:
        img_bytes = self.download_file(key)
        if not img_bytes:
            return None
        return self.load_image_from_bytes(img_bytes)

    def load_image_from_bytes(self, data: bytes) -> Optional[Image.Image]:
        try:
            image = Image.open(io.BytesIO(data))
            # Apply EXIF orientation to ensure images are rotated correctly
            # image = ImageOps.exif_transpose(image)
            return image.convert("RGB")
        except Exception:
            return None

    def delete_book_image(self, book_id: int, image_id: str):
        image_types = ["raw", "processed", "thumbnails", "fiducial"]
        for image_type in image_types:
            object_name = f"{book_id}/{image_type}/{image_id}.jpg"
            try:
                self.client.delete_object(Bucket=self.bucket_name, Key=object_name)
            except ClientError as e:
                logger.error(
                    f"Error deleting image {object_name} from bucket {self.bucket_name}: {e}"
                )
                raise e

    def move_book_image(
        self,
        book_id: int,
        image_id: str,
        source_prefix: str,
        destination_prefix: str,
    ):
        source_key = f"{book_id}/{source_prefix}/{image_id}.jpg"
        destination_key = f"{book_id}/{destination_prefix}/{image_id}.jpg"
        copy_source = {"Bucket": self.bucket_name, "Key": source_key}
        try:
            self.client.copy_object(
                Bucket=self.bucket_name,
                CopySource=copy_source,
                Key=destination_key,
                ContentType="image/jpeg",
                MetadataDirective="REPLACE",
            )
            self.client.delete_object(Bucket=self.bucket_name, Key=source_key)
        except ClientError as e:
            logger.error(
                "Error moving image %s -> %s in bucket %s: %s",
                source_key,
                destination_key,
                self.bucket_name,
                e,
            )
            raise e

    def delete_book_images(self, book_id: int):
        prefix = f"{book_id}/"
        response = self.client.list_objects_v2(Bucket=self.bucket_name, Prefix=prefix)
        objects_to_delete = [
            {"Key": item["Key"]} for item in response.get("Contents", [])
        ]

        if objects_to_delete:
            try:
                self.client.delete_objects(
                    Bucket=self.bucket_name, Delete={"Objects": objects_to_delete}
                )
            except ClientError as e:
                logger.error(
                    f"Error deleting images for book {book_id} from bucket {self.bucket_name}: {e}"
                )
                raise e
