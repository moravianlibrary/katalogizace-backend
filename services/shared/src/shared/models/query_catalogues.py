from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from enum import Enum
from .general import TaskOutput


class RuleMandatoriness(str, Enum):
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
    recommended_present: int
    recommended_total: int


class BookRecordAssessment(BaseModel):
    record_id: Optional[str] = None
    status: str
    score: QualityScore
    checks: list[QualityCheck]


class AuthorityId(BaseModel):
    authority_catalogue_name: Optional[str]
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
    country: list[str] = Field(default_factory=list)
    residence: list[str] = Field(default_factory=list)
    other: list[str] = Field(default_factory=list)


class RelatedName(BaseModel):
    a: Optional[str] = None
    q: Optional[str] = None
    d: Optional[str] = None
    id_0: Optional[str] = Field(None, alias="0")
    id_1: Optional[str] = Field(None, alias="1")


class ViafPersonRecord(BaseModel):
    viaf_record_id: str
    authority_ids: dict[str, str] = Field(default_factory=dict)
    authorized_name: AuthorizedName
    dates: LifeDates




class PersonRecord(BaseModel):
    record_id: str
    record_source: str
    viaf_record_id: Optional[str] = None
    authority_ids: dict[str, str] = Field(default_factory=dict)
    authorized_name: AuthorizedName
    dates: LifeDates
    places: Places
    occupation: list[str] = Field(default_factory=list)
    field_of_activity: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    gender: Optional[str] = None
    variants: list[RelatedName] = Field(default_factory=list)
    related_identities: list[RelatedName] = Field(default_factory=list)
    notes_bio: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    external_links: list[str] = Field(default_factory=list)
    levenshtein_sim: Optional[float] = None

class QueryCataloguesOutput(TaskOutput):
    existing_records_assessments: list[BookRecordAssessment]
    person_records: list[PersonRecord]

    raw_book_records: list[Dict[str, Any]]
    raw_person_records: list[Dict[str, Any]]
