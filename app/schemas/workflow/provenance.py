from pydantic import BaseModel
from enum import Enum


class Stage(str, Enum):
    DRAFT = "draft"
    MATCHED = "matched"
    VALIDATED = "validated"
    READY = "ready"


class StepKind(str, Enum):
    EXTRACTION = "extraction"
    ASSIGNMENT = "assignment"
    OCR = "ocr"
    DISAMBIGUATION = "disambiguation"
    NORMALIZATION = "normalization"
    AUTHORITY_SEARCH = "authority_search"
    AUTHORITY_MATCH = "authority_match"
    DEDUP_SEARCH = "dedup_search"
    DEDUP_MATCH = "dedup_match"
    TRANSLITERATION = "transliteration"
    HUMAN_EDIT = "human_edit"


class Step(BaseModel):
    kind: StepKind
    description: str
