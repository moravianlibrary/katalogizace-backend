from pydantic import BaseModel
from typing import List
from .general import TaskOutput
from enum import Enum


class f100Indicator(str, Enum):
    forename = "0"
    surname = "1"
    family_name = "3"


class PersonDisambiguationRecordOutput(BaseModel):
    record_id: str
    person_name: str
    MARC_first_indicator: f100Indicator
    match_probability: float
    reasoning: str


class PersonDisambiguationOutput(BaseModel):
    record_assessments: List[PersonDisambiguationRecordOutput]


class DisambiguationTaskOutput(TaskOutput):
    result: PersonDisambiguationOutput
