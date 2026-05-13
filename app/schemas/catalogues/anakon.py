from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from app.schemas.MARC.records import ExistingMARCRecordDataField

AnakonOpendataBases = Literal["SKC", "NKC", "AUT", "SCK"]


class AutocompleteContext(BaseModel):
    query: str
    field: str
    subfield: str
    limit: int = 20
    bases: list[AnakonOpendataBases]


class AggregationItem(BaseModel):
    value: str
    count: int


class AutocompletePersonContext(BaseModel):
    query: str
    limit: int = 20


class AutocompleteResponse(BaseModel):
    query: str
    field: str
    subfield: str
    suggestions: list[AggregationItem]


class FieldAggregationContext(BaseModel):
    query: str
    field: str
    subfield: str
    bases: list[str]
    library: str = "mzk"
    limit: int = 20


class FieldAggregationResponse(BaseModel):
    query: str
    field: str
    subfield: str
    items: list[AggregationItem]


class MatchingFieldItem(BaseModel):
    field: ExistingMARCRecordDataField
    count: int


class AutocompleteDictionaryContext(BaseModel):
    query: str
    field: Literal["df_650", "df_651", "df_655"]
    limit: int = 20
    dictionary: Literal["czenas", "eczenas"]


class AutocompleteDictionarySuggestion(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    a: str
    id_7: str | None = Field(default=None, alias="7", serialization_alias="7")


class AutocompletePersonSuggestion(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    a: str
    id_7: str = Field(default=None, alias="7", serialization_alias="7")
    d: str | None
