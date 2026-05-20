from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def load_project_dotenv() -> None:
    env_path = Path(__file__).resolve().parents[2] / ".env_local"
    if env_path.exists():
        load_dotenv(env_path)


load_project_dotenv()


class CommonSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_uri: str = Field(
        default="postgresql+asyncpg://app:password@localhost:5432/app",
        validation_alias="POSTGRES_URI",
    )
    s3_endpoint_internal: str | None = Field(default=None, validation_alias="S3_ENDPOINT_INTERNAL")
    s3_endpoint_public: str | None = Field(default=None, validation_alias="S3_ENDPOINT_PUBLIC")
    s3_access_key: str | None = Field(default=None, validation_alias="S3_ACCESS_KEY")
    s3_secret_key: str | None = Field(default=None, validation_alias="S3_SECRET_KEY")
    s3_bucket_name: str = Field(default="images", validation_alias="S3_BUCKET_NAME")

    webapp_url_cors: str = Field(default="*", validation_alias="WEBAPP_URL_CORS")
    max_image_upload_bytes: int = Field(
        default=25 * 1024 * 1024,
        validation_alias="MAX_IMAGE_UPLOAD_BYTES",
    )
    max_image_pixels: int = Field(
        default=80_000_000,
        validation_alias="MAX_IMAGE_PIXELS",
    )

    @field_validator("database_uri", mode="before")
    @classmethod
    def normalize_database_uri(cls, value: str | None) -> str:
        if value and value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return (
            value if value else "postgresql+asyncpg://app:password@localhost:5432/app"
        )

    @property
    def book_images_bucket(self) -> str:
        return self.s3_bucket_name


class ApiAuthSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    passwd_secret_key: str = Field(validation_alias="PASSWD_SECRET_KEY")
    passwd_algorithm: str = Field(default="HS256", validation_alias="PASSWD_ALGORITHM")
    passwd_access_token_expire_minutes: int = Field(
        default=10080,
        validation_alias="PASSWD_ACCESS_TOKEN_EXPIRE_MINUTES",
    )


class WorkflowSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    udpipe_service_url: str = Field(
        default="http://localhost:8001", validation_alias="UDPIPE_SERVICE_URL"
    )
    api_model: str = Field(default="qwen/qwen2.5-vl-7b", validation_alias="API_MODEL")
    api_base_url: str = Field(
        default="http://localhost:1234/v1", validation_alias="API_BASE_URL"
    )
    api_key: str = Field(default="lm-studio", validation_alias="API_KEY")
    anakon_elastic_username: str | None = Field(
        default=None, validation_alias="ANAKON_ELASTIC_USERNAME"
    )
    anakon_elastic_password: str | None = Field(
        default=None, validation_alias="ANAKON_ELASTIC_PASSWORD"
    )
    anakon_elastic_url: str | None = Field(
        default=None, validation_alias="ANAKON_ELASTIC_URL"
    )


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    hatchet_client_host: str = Field(validation_alias="HATCHET_CLIENT_HOST")


class LibrarySettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", env_prefix="LIBRARY_")

    sigla: str = "BOA001"
    name: str = "Moravská zemská knihovna"
    MARC_agency: str = "CZ"
    MARC_organization_code: str = "CZ-BrMZK"


@lru_cache
def get_common_settings() -> CommonSettings:
    return CommonSettings()


@lru_cache
def get_api_auth_settings() -> ApiAuthSettings:
    # BaseSettings loads required values from environment at runtime.
    return ApiAuthSettings()  # type: ignore[call-arg]  # pyright: ignore[reportCallIssue]


@lru_cache
def get_workflow_settings() -> WorkflowSettings:
    return WorkflowSettings()


@lru_cache
def get_worker_settings() -> WorkerSettings:
    # BaseSettings loads required values from environment at runtime.
    return WorkerSettings()  # type: ignore[call-arg]  # pyright: ignore[reportCallIssue]


@lru_cache
def get_library_settings() -> LibrarySettings:
    return LibrarySettings()
