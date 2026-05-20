import boto3
import logging
from botocore.client import Config
from botocore.exceptions import ClientError
logger = logging.getLogger(__name__)

class PresignS3Client:
    def __init__(self, endpoint_url, access_key, secret_key, bucket_name):
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4"),
            region_name="us-west-2",
            verify=True,
        )
        self.bucket_name = bucket_name

    def get_signed_url(self, key: str, ttl_seconds: int = 10000) -> str | None:
        try:
            response = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": key},
                ExpiresIn=ttl_seconds,
            )
        except ClientError as e:
            logging.error(e)
            return None

        return response


    def post_signed_url(
        self,
        key: str,
        ttl_seconds: int = 300,
        max_content_length: int | None = None,
    ):
        conditions = None
        if max_content_length is not None:
            conditions = [["content-length-range", 1, max_content_length]]

        return self.client.generate_presigned_post(
            Bucket=self.bucket_name,
            Key=key,
            ExpiresIn=ttl_seconds,
            Conditions=conditions,
        )

    def object_exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code")
            if error_code in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise
