import os
import certifi
from openai import OpenAI
from shared import MinIOClient
from pymongo import AsyncMongoClient
from typing import Iterable
from openai.types.chat import ChatCompletionMessageParam
import logging
from shared.db.db_operations import DBBookService
from dotenv import load_dotenv
from PyZ3950 import zoom
from shared.workflows.tasks.query_catalogues.query_catalogues_helpers import (
    configure_utf8_connection,
)

load_dotenv("/Users/vojtechmacala/Dev/katalogizace-backend/.env_local")

logger = logging.getLogger(__name__)


class Services:
    def __init__(self):
        self.vision_model = os.getenv("API_MODEL", "qwen/qwen2.5-vl-7b")
        self.text_model = os.getenv("API_MODEL", "qwen/qwen2.5-vl-7b")
        self.storage = MinIOClient(
            endpoint_url=os.getenv("MINIO_ENDPOINT"),
            access_key=os.getenv("MINIO_ACCESS_KEY"),
            secret_key=os.getenv("MINIO_SECRET_KEY"),
        )
        self.llm = OpenAI(
            base_url=os.getenv("OPENAI_BASE_URL", "http://localhost:1234/v1"),
            api_key=os.getenv("OPENAI_API_KEY", "lm-studio"),
        )

        self.llm_api = OpenAI(
            base_url=os.getenv("API_BASE_URL", "http://localhost:1234/v1"),
            api_key=os.getenv("API_KEY", "lm-studio"),
        )

        # Initialize MongoDB client for workflows
        mongodb_uri = os.getenv(
            "MONGODB_URI",
            "mongodb://katalogizace:your-password@mongodb:27017/katalogizace",
        )
        db_client = AsyncMongoClient(
            mongodb_uri,
            serverSelectionTimeoutMS=5000,
            uuidRepresentation="standard",
            tls=True,
            tlsAllowInvalidCertificates=False,
            tlsCAFile=certifi.where(),
        )
        self.AUT_connection = zoom.Connection("aleph.nkp.cz", 9991)
        self.AUT_connection.databaseName = "AUT"
        configure_utf8_connection(self.AUT_connection)
        mongodb_db = os.getenv("MONGODB_DB", "katalogizace_db")
        db = db_client.get_database(mongodb_db)
        self.db_service = DBBookService(db)


class LLMAdapter:
    def __init__(self, openai_client: OpenAI):
        """

        Args:
            openai_client: The OpenAI client instance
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
