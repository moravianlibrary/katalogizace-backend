from app.core.database.db import AsyncSessionLocal
from app.core.settings import get_common_settings
from app.minio_storage.MinIOClient import MinIOClient


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def get_minio_client():
    settings = get_common_settings()
    return MinIOClient(
        endpoint_url=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_bucket_name,
    )
