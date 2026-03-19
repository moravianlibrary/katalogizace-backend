from app.core.database.db import AsyncSessionLocal
from app.core.settings import get_common_settings
from app.object_storage.PresignS3Client import PresignS3Client
from app.object_storage.S3Client import S3Client


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def get_s3_client() -> S3Client:
    settings = get_common_settings()
    return S3Client(
        endpoint_url=settings.s3_endpoint_internal,
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        bucket_name=settings.s3_bucket_name,
    )


def get_presign_s3_client() -> PresignS3Client | None:
    settings = get_common_settings()
    if not settings.s3_endpoint_public:
        return None
    return PresignS3Client(
        endpoint_url=settings.s3_endpoint_public,
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        bucket_name=settings.s3_bucket_name,
    )
