from app.core.database.db import AsyncSessionLocal
from app.core.settings import get_common_settings
from app.object_storage.S3Client import S3Client


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def get_s3_client():
    settings = get_common_settings()
    return S3Client(
        endpoint_url=settings.s3_endpoint,
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        bucket_name=settings.s3_bucket_name,
    )
