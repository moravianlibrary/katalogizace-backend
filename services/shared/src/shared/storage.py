import boto3
from typing import Optional
import os
import io
from botocore.exceptions import ClientError


class MinIOClient:
    def __init__(self):
        self.client = boto3.client(
            "s3",
            endpoint_url=os.getenv("MINIO_ENDPOINT"),
            aws_access_key_id=os.getenv("MINIO_ACCESS_KEY"),
            aws_secret_access_key=os.getenv("MINIO_SECRET_KEY"),
            verify=False,
        )

    def upload_image(
        self, bucket_name: str, object_name: str, data: io.BytesIO, length: int
    ):
        try:
            try:
                self.client.head_bucket(Bucket=bucket_name)
            except ClientError as e:
                error_code = int(e.response["Error"]["Code"])
                if error_code == 404:
                    self.client.create_bucket(Bucket=bucket_name)
                    print(f"Created bucket: {bucket_name}")
                else:
                    raise e

            data.seek(0)

            result = self.client.upload_fileobj(
                data, bucket_name, object_name, ExtraArgs={"ContentType": "image/jpeg"}
            )

            print(f"Successfully uploaded {object_name} to {bucket_name}")

        except ClientError as e:
            print(f"Error uploading {object_name}: {e}")
            raise e

    def download_file(self, bucket: str, key: str) -> Optional[bytes]:
        try:
            response = self.client.get_object(Bucket=bucket, Key=key)
            return response["Body"].read()
        except Exception as e:
            print(f"download failed: {e}")
            return None
