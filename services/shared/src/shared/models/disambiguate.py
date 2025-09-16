from pydantic import BaseModel
from typing import List
from .general import TaskOutput


class AuthorDisambiguationRecordOutput(BaseModel):
    record_id: str
    author_name: str
    match_probability: float
    reasoning: str


class AuthorDisambiguationOutput(BaseModel):
    record_assessments: List[AuthorDisambiguationRecordOutput]


class DisambiguationTaskOutput(TaskOutput):
    result: AuthorDisambiguationOutput
