import os
from openai import OpenAI
from shared import MinIOClient


class Services:
    def __init__(self):
        print(os.getenv("MINIO_ENDPOINT"))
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
            base_url=os.getenv("API_BASE_URL"), api_key=os.getenv("API_KEY")
        )
