import logging
import time
from dataclasses import dataclass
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
from app.core.settings import (
    get_common_settings,
    get_workflow_settings,
    get_library_settings,
)

logger = logging.getLogger(__name__)
common_settings = get_common_settings()
workflow_settings = get_workflow_settings()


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
        self.vision_model = workflow_settings.api_model
        self.text_model = workflow_settings.api_model
        self.library_config = get_library_settings()
        self.udpipe_service_url = workflow_settings.udpipe_service_url
        self.storage = MinIOClient(
            endpoint_url=common_settings.minio_endpoint,
            access_key=common_settings.minio_access_key,
            secret_key=common_settings.minio_secret_key,
            bucket_name=common_settings.minio_bucket_name,
        )

        self.llm_api = LLMAdapter(
            OpenAI(
                base_url=workflow_settings.api_base_url,
                api_key=workflow_settings.api_key,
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
        max_retries: int = 2,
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
    STRUCTURED_OUTPUT_MAX_RETRIES = 2
    STRUCTURED_OUTPUT_RETRY_DELAY_SECONDS = 0.5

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
        retries = self.STRUCTURED_OUTPUT_MAX_RETRIES
        delay = self.STRUCTURED_OUTPUT_RETRY_DELAY_SECONDS
        last_exception = None

        for attempt in range(retries + 1):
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
                last_exception = e
                if attempt < retries:
                    logger.warning(
                        "Structured LLM call failed (attempt %s/%s): %s. Retrying in %ss",
                        attempt + 1,
                        retries + 1,
                        e,
                        delay,
                    )
                    time.sleep(delay)
                    delay *= 2
                else:
                    logger.error(
                        f"Structured LLM call failed after {retries + 1} attempts: {e}",
                        exc_info=True,
                    )

        raise last_exception  # type: ignore
