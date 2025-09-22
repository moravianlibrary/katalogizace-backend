from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum
from .general import TaskOutput


class RuleMandatoriness(str, Enum):
    REQUIRED = "required"
    REQUIRED_IF_APPLICABLE = "required_if_applicable"
    RECOMMENDED = "recommended"


class QualityCheck(BaseModel):
    """Represents a single check in the RDA quality assessment."""

    name: str
    rule: RuleMandatoriness
    ok: bool
    evidence: Optional[Any] = None


class QualityScore(BaseModel):
    """Represents the scoring summary of the quality assessment."""

    required_present: int
    required_total: int
    required_if_applicable_present: int
    required_if_applicable_total: int
    recommended_present: int
    recommended_total: int


class BookRecordAssessment(BaseModel):
    """The complete quality assessment for a single found book record."""

    record_id: Optional[str] = None
    status: str
    score: QualityScore
    checks: List[QualityCheck]


class RecordId(BaseModel):
    id_001: Optional[str] = Field(None, alias="001")
    id_003: Optional[str] = Field(None, alias="003")


class OtherId(BaseModel):
    type: Optional[str]
    value: str


class AuthorizedName(BaseModel):
    a: Optional[str] = None
    q: Optional[str] = None
    d: Optional[str] = None
    c: Optional[str] = None
    id_0: Optional[str] = Field(None, alias="0")
    id_7: Optional[str] = Field(None, alias="7")


class LifeDates(BaseModel):
    birth: Optional[str] = None
    death: Optional[str] = None


class Places(BaseModel):
    birth: Optional[str] = None
    death: Optional[str] = None
    country: List[str] = Field(default_factory=list)
    residence: List[str] = Field(default_factory=list)
    other: List[str] = Field(default_factory=list)


class RelatedName(BaseModel):
    a: Optional[str] = None
    q: Optional[str] = None
    d: Optional[str] = None
    id_0: Optional[str] = Field(None, alias="0")
    id_1: Optional[str] = Field(None, alias="1")


class AuthorRecord(BaseModel):
    record_id: RecordId
    other_ids: List[OtherId] = Field(default_factory=list)
    authorized_name: AuthorizedName
    dates: LifeDates
    places: Places
    occupation: List[str] = Field(default_factory=list)
    field_of_activity: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=list)
    gender: Optional[str] = None
    variants: List[RelatedName] = Field(default_factory=list)
    related_identities: List[RelatedName] = Field(default_factory=list)
    notes_bio: List[str] = Field(default_factory=list)
    sources: List[str] = Field(default_factory=list)
    external_links: List[str] = Field(default_factory=list)
    levenshtein_sim: float = None


class QueryCataloguesOutput(TaskOutput):
    existing_records_assessments: List[BookRecordAssessment]
    author_records: List[AuthorRecord]

    raw_book_records: List[Dict[str, Any]]
    raw_author_records: List[Dict[str, Any]]
