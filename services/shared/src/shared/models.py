from pydantic import BaseModel
from typing import Optional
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


class BibliographyRecord(BaseModel):
    title: Optional[str] = None
    subtitle: Optional[str] = None
    author: Optional[str] = None
    place_of_publishing: Optional[str] = None
    year_of_publishing: Optional[int] = None
    edition: Optional[str] = None
    series: Optional[str] = None
    publisher: Optional[str] = None
    translation: Optional[str] = None
    illustration: Optional[str] = None
    notes: Optional[str] = None
