import os
import time
import logging
from dataclasses import dataclass
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Iterable, Callable, TypeVar, AsyncIterator
from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel
from PyZ3950 import zoom
from sqlalchemy.ext.asyncio import AsyncSession
from app.minio_storage.MinIOClient import MinIOClient
from app.repositories.book_repository import BookRepository
from app.repositories.image_repository import ImageRepository
from app.repositories.warning_repository import WarningRepository
from app.repositories.city_marc_repository import CityMARCRepository
from app.services.book_service import BookService
from app.services.image_service import ImageService
from app.workflows.connection_pool import Z3950ConnectionPool
from app.core.database.db import AsyncSessionLocal
from .config import LibraryConfig

###### Local .env loading ######
# Load .env_local from project root
from dotenv import load_dotenv

env_path = Path(__file__).parent.parent.parent / ".env_local"
if env_path.exists():
    load_dotenv(env_path)
##################################

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass
class WorkflowDbServices:
    session: AsyncSession
    book_service: BookService
    image_service: ImageService
    city_marc_repository: CityMARCRepository
    warning_repository: WarningRepository


class WorkflowServices:
    def __init__(self):
        self._cities_MARC_lookup = None  # lazy loaded when first accessed
        self.vision_model = os.getenv("API_MODEL", "qwen/qwen2.5-vl-7b")
        self.text_model = os.getenv("API_MODEL", "qwen/qwen2.5-vl-7b")
        self.library_config = LibraryConfig()
        self.udpipe_service_url = os.getenv(
            "UDPIPE_SERVICE_URL", "http://localhost:8001"
        )
        self.storage = MinIOClient(
            endpoint_url=os.getenv("MINIO_ENDPOINT"),
            access_key=os.getenv("MINIO_ACCESS_KEY"),
            secret_key=os.getenv("MINIO_SECRET_KEY"),
            bucket_name=os.getenv("MINIO_BUCKET_NAME", "images"),
        )

        self.llm_api = LLMAdapter(
            OpenAI(
                base_url=os.getenv("API_BASE_URL", "http://localhost:1234/v1"),
                api_key=os.getenv("API_KEY", "lm-studio"),
            )
        )

        self.connection_pool = Z3950ConnectionPool()

    @asynccontextmanager
    async def db_session_scope(self) -> AsyncIterator[WorkflowDbServices]:
        session = AsyncSessionLocal()
        try:
            book_repository = BookRepository(db=session)
            image_repository = ImageRepository(db=session)
            warning_repository = WarningRepository(db=session)
            city_marc_repository = CityMARCRepository(db=session)

            image_service = ImageService(image_repository=image_repository)
            book_service = BookService(
                book_repository, warning_repository, self.storage, image_service
            )

            yield WorkflowDbServices(
                session=session,
                book_service=book_service,
                image_service=image_service,
                city_marc_repository=city_marc_repository,
                warning_repository=warning_repository,
            )
        finally:
            await session.close()

    async def close(self):
        """Close shared resources"""
        self.connection_pool.close_all()

    def get_aut_connection(self):
        """Get AUT connection from pool"""
        return self.connection_pool.get_connection("aleph.nkp.cz", 9991, "AUT")

    def get_skc_connection(self):
        """Get SKC connection from pool"""
        return self.connection_pool.get_connection("aleph.nkp.cz", 9991, "SKC")

    def get_loc_connection(self):
        """Get LOC connection from pool"""
        return self.connection_pool.get_connection("lx2.loc.gov", 210, "LCDB")

    def get_sudoc_connection(self):
        """Get SUDOC connection from pool"""
        return self.connection_pool.get_connection(
            "carmin.sudoc.abes.fr", 210, "abes-z39-public"
        )

    def with_z3950_retry(
        self,
        operation: Callable[[], T],
        max_retries: int = 3,
        initial_delay: float = 1.0,
        operation_name: str = "Z39.50 operation",
    ) -> T:
        last_exception = None
        delay = initial_delay

        for attempt in range(max_retries + 1):
            try:
                return operation()
            except (zoom.ConnectionError, zoom.UnexpectedCloseError) as e:
                last_exception = e
                if attempt < max_retries:
                    logger.warning(
                        f"{operation_name} failed (attempt {attempt + 1}/{max_retries + 1}): {e}. "
                        f"Retrying in {delay}s..."
                    )
                    time.sleep(delay)
                    delay *= 2
                else:
                    logger.error(
                        f"{operation_name} failed after {max_retries + 1} attempts: {e}"
                    )
            except Exception as e:
                logger.error(f"{operation_name} failed with non-retryable error: {e}")
                raise

        raise last_exception  # type: ignore

    def close_connections(self):
        """close all z39.50 connections"""
        self.connection_pool.close_all()


class LLMAdapter:
    def __init__(self, openai_client: OpenAI):
        """

        args:
            openai_client: the openai client instance
        """
        self.client = openai_client

    def chat_completion(
        self,
        model: str,
        messages: Iterable[ChatCompletionMessageParam],
        temperature: float = 0.1,
    ) -> str:
        logger.info(f"Calling LLM API with model: {model}")

        try:
            completion = self.client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
            )
            logger.info(
                f"LLM API call successful. Tokens used: "
                f"{getattr(completion.usage, 'total_tokens', 'unknown')}"
            )
            if not completion.choices or not completion.choices[0].message.content:
                raise ValueError("LLM response is empty or malformed")
            return completion.choices[0].message.content
        except Exception as e:
            logger.error(f"LLM API call failed: {e}", exc_info=True)
            raise

    def chat_completion_structured_output(
        self,
        model: str,
        messages: Iterable[ChatCompletionMessageParam],
        response_format: type[BaseModel],  # Accepts the Pydantic Class
        temperature: float = 0.1,
    ) -> BaseModel:
        logger.info(f"Calling LLM API with model: {model}")

        try:
            completion = self.client.beta.chat.completions.parse(
                model=model,
                messages=messages,
                temperature=temperature,
                response_format=response_format,
            )

            usage = getattr(completion.usage, "total_tokens", "unknown")
            logger.info(f"Structured LLM call successful. Tokens used: {usage}")

            parsed_response = completion.choices[0].message.parsed

            if not parsed_response:
                if completion.choices[0].message.refusal:
                    raise ValueError(
                        f"Model refused to generate structure: {completion.choices[0].message.refusal}"
                    )
                raise ValueError("LLM failed to parse structure")

            return parsed_response

        except Exception as e:
            logger.error(f"Structured LLM call failed: {e}", exc_info=True)
            raise
