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


class BookRecordAssessment(BaseModel):
    record_id: str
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


class AUTAttribute(Enum):
    """Z39.50 attributes for AUT (Authority) database search."""

    PERSONAL_NAME = 1  # Osobní jméno
    CORPORATE_NAME = 2  # Název korporace
    CONFERENCE_NAME = 3  # Název konference
    UNIFORM_TITLE = 6  # Unifikovaný název
    IDENTIFICATION_NUMBER = 12  # Identifikační číslo

    SUBJECT_HEADING = 21  # Předmětové heslo
    GEOGRAPHIC_NAME = 58  # Geografické jméno

    PERSONAL_NAME_EXTENDED = 1003  # Osobní jméno
    PERSONAL_NAME_VARIANT = 1004  # Osobní jméno
    CORPORATE_NAME_EXTENDED = 1005  # Název korporace
    CONFERENCE_NAME_EXTENDED = 1006  # Název konference
    STANDARD_IDENTIFIER = 1007  # Standardní identifikátor
    SYSTEM_NUMBER = 1032  # Systémové číslo
    ANYWHERE = 1035  # Kdekoliv (všechna pole)

    PROCESSED = 2000  # Zpracováno
    PROPOSALS = 2001  # Návrhy

    PERSONAL_NAME_WITH_ID = 2003  # Osobní jméno + ident. číslo (pouze pro rejstřík)
    CORPORATE_CONFERENCE_WITH_ID = (
        2005  # Název korp./konf. + ident. číslo (pouze pro rejstřík)
    )

    KONSPEKT_SUBJECT = 5005  # Konspekt u předmětových hesel (pouze pro rejstřík)
    CHRONOLOGICAL_DATA = 5010  # Chronologický údaj
    FORMAL_DESCRIPTOR = 5011  # Formální deskriptor
    KONSPEKT_ENTRY = (
        5015  # Konspekt - vlastní heslo (spolehlivé jen pro slovní vyjádření)
    )
    OLD_PRINTS_CITIES = 5059  # Města pro staré tisky


class RuleMandatoriness(Enum):
    REQUIRED = "required"
    REQUIRED_IF_APPLICABLE = "required_if_applicable"
    RECOMMENDED = "recommended"
