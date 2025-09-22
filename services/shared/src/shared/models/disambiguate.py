from pydantic import BaseModel
from typing import List
from .general import TaskOutput
from enum import Enum


class f100Indicator(str, Enum):
    forename = "0"
    surname = "1"
    family_name = "3"


class AuthorDisambiguationRecordOutput(BaseModel):
    record_id: str
    author_name: str
    MARC_first_indicator: f100Indicator
    match_probability: float
    reasoning: str


class AuthorDisambiguationOutput(BaseModel):
    record_assessments: List[AuthorDisambiguationRecordOutput]


class DisambiguationTaskOutput(TaskOutput):
    result: AuthorDisambiguationOutput
