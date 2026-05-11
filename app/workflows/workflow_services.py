import logging
from dataclasses import dataclass
from contextlib import asynccontextmanager
from typing import Iterable, Callable, TypeVar, AsyncIterator
import stamina
from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel
from PyZ3950 import zoom
from sqlalchemy.ext.asyncio import AsyncSession
from app.object_storage.S3Client import S3Client
from app.repositories.book_repository import BookRepository
from app.repositories.image_repository import ImageRepository
from app.repositories.warning_repository import WarningRepository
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
    warning_repository: WarningRepository


class WorkflowServices:
    def __init__(self):
        self.vision_model = workflow_settings.api_model
        self.text_model = workflow_settings.api_model
        self.library_config = get_library_settings()
        self.udpipe_service_url = workflow_settings.udpipe_service_url
        self.storage = S3Client(
            endpoint_url=common_settings.s3_endpoint_internal,
            access_key=common_settings.s3_access_key,
            secret_key=common_settings.s3_secret_key,
            bucket_name=common_settings.s3_bucket_name,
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

            image_service = ImageService(image_repository=image_repository)

            book_service = BookService(
                book_repository=book_repository,
                warning_repository=warning_repository,
                s3_storage_client=self.storage,
                image_service=image_service,
                presign_s3_storage_client=None,
            )

            yield WorkflowDbServices(
                session=session,
                book_service=book_service,
                image_service=image_service,
                warning_repository=warning_repository,
            )
        finally:
            await session.close()

    async def close(self):
        """Close shared resources"""
        self.connection_pool.close_all()

    def get_MOKKA_connection(self):
        """GET MOKKA (Hungarian Common Catalogue) connection from the pool"""
        return self.connection_pool.get_connection("z3950.mokka.hu", 2210, "MOKKA")

    def get_AUT_connection(self):
        """Get AUT connection from pool"""
        return self.connection_pool.get_connection("aleph.nkp.cz", 9991, "AUT")

    def get_SKC_connection(self):
        """Get SKC connection from pool"""
        return self.connection_pool.get_connection("aleph.nkp.cz", 9991, "SKC")

    def get_ANL_connection(self):
        """Get ANL connection from pool"""
        return self.connection_pool.get_connection("aleph.nkp.cz", 9991, "ANL")

    def get_RSL_connection(self):
        return self.connection_pool.get_connection("aleph.rsl.ru", 9909, "rsl01")

    def get_MZK01_connection(self):
        """Get MZK01 connection from pool"""
        return self.connection_pool.get_connection("aleph.mzk.cz", 9991, "MZK01-UTF")

    def get_MZK03_connection(self):
        """Get MZK03 connection from pool"""
        return self.connection_pool.get_connection("aleph.mzk.cz", 9991, "MZK03-UTF")

    def get_LOC_connection(self):
        """Get LOC connection from pool"""
        return self.connection_pool.get_connection("lx2.loc.gov", 210, "LCDB")

    def get_SUDOC_connection(self):
        """Get SUDOC connection from pool"""
        return self.connection_pool.get_connection(
            "carmin.sudoc.abes.fr", 210, "abes-z39-public"
        )
    
    def get_SBN_connection(self):
        """Get SBN connection from pool"""
        return self.connection_pool.get_connection("opac.sbn.it", 3950, "nopac")

    def with_z3950_retry(
        self,
        operation: Callable[[], T],
        max_retries: int = 2,
        initial_delay: float = 1.0,
        operation_name: str = "Z39.50 operation",
    ) -> T:
        try:
            for attempt in stamina.retry_context(
                on=(zoom.ConnectionError, zoom.UnexpectedCloseError),
                attempts=max_retries + 1,
                wait_initial=initial_delay,
                wait_exp_base=2,
                wait_jitter=0.0,
            ):
                with attempt:
                    return operation()
        except (zoom.ConnectionError, zoom.UnexpectedCloseError) as e:
            logger.error(
                f"{operation_name} failed after {max_retries + 1} attempts: {e}"
            )
            raise
        except Exception as e:
            logger.error(f"{operation_name} failed with non-retryable error: {e}")
            raise

        raise RuntimeError("Retry context exited without returning or raising")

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

        try:
            for attempt in stamina.retry_context(
                on=Exception,
                attempts=retries + 1,
                wait_initial=self.STRUCTURED_OUTPUT_RETRY_DELAY_SECONDS,
                wait_exp_base=2,
                wait_jitter=0.0,
            ):
                with attempt:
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
            logger.error(
                f"Structured LLM call failed after {retries + 1} attempts: {e}",
                exc_info=True,
            )
            raise

        raise RuntimeError("Retry context exited without returning or raising")
