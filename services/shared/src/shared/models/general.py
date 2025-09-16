from pydantic import BaseModel


from datetime import datetime
from enum import Enum


class ImageUploadRequest(BaseModel):
    batch_id: str
    files: list[str]


class BatchStatus(Enum):
    finished = "finished"
    waiting = "waiting"


class ProcessingResult(BaseModel):
    batch_id: str
    status: BatchStatus
    processed_files: list[str]
    created_at: datetime


class TaskOutput(BaseModel):
    status: str
