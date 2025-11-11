from pydantic import BaseModel
from typing import Optional, Any
from enum import Enum


class RuleMandatoriness(Enum):
    REQUIRED = "required"
    REQUIRED_IF_APPLICABLE = "required_if_applicable"
    RECOMMENDED = "recommended"


class QualityCheck(BaseModel):
    name: str
    rule: RuleMandatoriness
    ok: bool
    evidence: Optional[Any] = None


class QualityScore(BaseModel):
    required_present: int
    required_total: int
    required_if_applicable_present: int
    required_if_applicable_total: int


class BookRecordAssessment(BaseModel):
    record_id: str
    status: str
    score: QualityScore
    checks: list[QualityCheck]
