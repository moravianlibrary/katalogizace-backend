import boto3
import logging
from botocore.client import Config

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

    def get_signed_url(self, key: str, ttl_seconds: int = 10000) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": key},
            ExpiresIn=ttl_seconds,
        )
