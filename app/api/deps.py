from pwdlib import PasswordHash
from pydantic_settings import BaseSettings
from pymongo import AsyncMongoClient
from app.core.database.db import AsyncSessionLocal
from contextlib import asynccontextmanager
import os
from fastapi.security import (
    HTTPBearer,
    OAuth2PasswordBearer,
)
from app.workflows.tasks.query_catalogues.z39_50_helpers import (
    configure_utf8_connection,
)

from PyZ3950.zoom import Connection
from pathlib import Path

from dotenv import load_dotenv

###### Local .env loading ######
# Load .env_local from project root
env_path = Path(__file__).parent.parent.parent / ".env_local"
if env_path.exists():
    load_dotenv(env_path)
################################


class Settings(BaseSettings):
    mongodb_uri: str = os.getenv(
        "MONGODB_URI", "mongodb://katalogizace:your-password@mongodb:27017/katalogizace"
    )
    mongodb_db: str = os.getenv("MONGODB_DB", "katalogizace_db")
    PASSWD_SECRET_KEY: str | None = os.getenv("PASSWD_SECRET_KEY")
    if not PASSWD_SECRET_KEY:
        raise ValueError("PASSWD_SECRET_KEY environment variable is not set")
    PASSWD_ALGORITHM: str = os.getenv("PASSWD_ALGORITHM", "HS256")
    PASSWD_ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("PASSWD_ACCESS_TOKEN_EXPIRE_MINUTES", "10080")
    )


settings = Settings()
client: AsyncMongoClient | None = None
bearer = HTTPBearer(auto_error=False)
password_hash = PasswordHash.recommended()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")
require_token = oauth2_scheme


@asynccontextmanager
async def lifespan(app):
    print("Starting up and connecting to MongoDB...")
    global client
    client = AsyncMongoClient(
        settings.mongodb_uri,
        serverSelectionTimeoutMS=5000,
        uuidRepresentation="standard",
        # tls=True,
        # tlsAllowInvalidCertificates=False,
        # tlsCAFile=certifi.where(),
    )
    await client.admin.command("ping")

    # # Create indexes
    db = client.get_database(settings.mongodb_db)
    await db["users"].create_index("email", unique=True)
    await db["batches"].create_index("batch_id", unique=True)
    await db["book_records"].create_index("book_id", unique=True)

    yield
    await client.close()


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
    # assert client is not None, "DB client not initialized"
    # db = client.get_database(settings.mongodb_db)
    # return db


def get_AUT_zoom_connection():
    connection = Connection("aleph.nkp.cz", 9991)
    connection.databaseName = "AUT"
    # Configure UTF-8
    configure_utf8_connection(connection)
    return connection


def get_NKC_zoom_connection():
    connection = Connection("aleph.nkp.cz", 9991)
    connection.databaseName = "NKC"
    # Configure UTF-8
    configure_utf8_connection(connection)
    return connection


def get_SKC_zoom_connection():
    connection = Connection("aleph.nkp.cz", 9991)
    connection.databaseName = "SKC"
    # Configure UTF-8
    configure_utf8_connection(connection)
    return connection


def get_LOC_zoom_connection():
    connection = Connection("lx2.loc.gov", 210)
    connection.databaseName = "LCDB"
    connection.elementSetName = "F"
    # Configure UTF-8
    configure_utf8_connection(connection)
    return connection


def get_SUDOC_zoom_connection():
    connection = Connection("carmin.sudoc.abes.fr", 210)
    connection.databaseName = "abes-z39-public"
    connection.elementSetName = "F"
    configure_utf8_connection(connection)
    return connection


def get_minio_client():
    from app.minio_storage.MinIOClient import MinIOClient

    minio_client = MinIOClient(
        endpoint_url=os.getenv("MINIO_ENDPOINT"),
        access_key=os.getenv("MINIO_ACCESS_KEY"),
        secret_key=os.getenv("MINIO_SECRET_KEY"),
        bucket_name=os.getenv("MINIO_BUCKET_NAME", "images"),
    )
    return minio_client
