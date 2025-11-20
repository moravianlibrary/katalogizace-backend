from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum
import uuid


class AuthorityId(BaseModel):
    authority_catalogue_name: Optional[str]
    value: str


class NameField(BaseModel):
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


class PersonRecord(BaseModel):
    record_id: str
    record_source: str
    viaf_record_id: Optional[str] = None
    authority_ids: dict[str, str] = Field(default_factory=dict)
    name_field: NameField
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


class Role(str, Enum):
    AUTHOR = "aut"
    COMPILER = "com"
    TRANSLATOR = "trl"
    EDITOR = "edt"
    ILLUSTRATOR = "ill"
    PRINTER = "prt"
    ANTECEDENT = "ant"


class ResponsiblePerson(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    authority_id: Optional[str] = None
    name: str
    lemmatized_name: str
    roles: list[Role] = Field(default_factory=list)
