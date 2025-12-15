from pwdlib import PasswordHash
from pydantic_settings import BaseSettings
from pymongo import AsyncMongoClient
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


settings = Settings()
client: AsyncMongoClient | None = None
bearer = HTTPBearer(auto_error=False)


SECRET_KEY = "7374b555efac98419af07c99b86b71946b6a2f65d26b90816d6003a896e1eac3"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days


password_hash = PasswordHash.recommended()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")
require_token = oauth2_scheme

# def require_token(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
#     """Dependency to require a valid bearer token for authentication."""
#     if credentials is None or not credentials.scheme.lower() == "bearer":
#         # Force browsers/clients to prompt correctly:
#         raise HTTPException(
#             status_code=401,
#             detail="Not authenticated",
#             headers={"WWW-Authenticate": "Bearer"},
#         )
#     token = credentials.credentials

#     if not secrets.compare_digest(token, os.getenv("API_AUTH_KEY", "")):
#         raise HTTPException(status_code=401, detail="Invalid token")
#     return {"token": token}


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
    from app.minio_storage.MinIOClient import MinIOClient

    minio_client = MinIOClient(
        endpoint_url=os.getenv("MINIO_ENDPOINT"),
        access_key=os.getenv("MINIO_ACCESS_KEY"),
        secret_key=os.getenv("MINIO_SECRET_KEY"),
        bucket_name=os.getenv("MINIO_BUCKET_NAME", "images"),
    )
    return minio_client
