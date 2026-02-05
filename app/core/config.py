from pydantic import field_validator
from pydantic_settings import BaseSettings
import os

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
    database_uri: str = os.getenv(
        "POSTGRES_URI", "postgresql+asyncpg://app:password@localhost:5432/app"
    )

    @field_validator("database_uri", mode="before")
    @classmethod
    def assemble_db_connection(cls, v: str | None) -> str:
        if v and v.startswith("postgresql://"):
            return v.replace("postgresql://", "postgresql+asyncpg://", 1)
        return v


settings = Settings()
