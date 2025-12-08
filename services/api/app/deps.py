from pydantic_settings import BaseSettings
from pymongo import AsyncMongoClient
from contextlib import asynccontextmanager
import os
from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader
from shared.workflows.tasks.query_catalogues.z39_50_helpers import (
    configure_utf8_connection,
)

from PyZ3950.zoom import Connection
import secrets

# from dotenv import load_dotenv
# load_dotenv("../../.env_local")


class Settings(BaseSettings):
    mongodb_uri: str = os.getenv(
        "MONGODB_URI", "mongodb://katalogizace:your-password@mongodb:27017/katalogizace"
    )
    mongodb_db: str = os.getenv("MONGODB_DB", "katalogizace_db")


settings = Settings()
client: AsyncMongoClient | None = None

API_KEY = os.getenv("API_AUTH_KEY", "")
API_KEY_NAME = "KATALOGIZACE-API-KEY"

if not API_KEY:
    raise ValueError("API_AUTH_KEY environment variable must be set.")

api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)


async def get_api_key(api_key: str = Depends(api_key_header)):
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API Key",
        )
    if secrets.compare_digest(api_key, API_KEY):
        return api_key
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API Key",
        )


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
    # db = client.get_database(settings.mongodb_db)
    # await db.book_records.create_index("book_id", unique=True)
    # await db.book_records.create_index("batch_id")
    # await db.book_records.create_index("state")

    yield
    await client.close()


def get_db():
    assert client is not None, "DB client not initialized"
    db = client.get_database(settings.mongodb_db)
    return db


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
    from shared.storage import MinIOClient

    minio_client = MinIOClient(
        endpoint_url=os.getenv("MINIO_ENDPOINT"),
        access_key=os.getenv("MINIO_ACCESS_KEY"),
        secret_key=os.getenv("MINIO_SECRET_KEY"),
    )
    return minio_client
