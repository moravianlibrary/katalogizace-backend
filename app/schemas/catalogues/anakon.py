from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

AnakonOpendataBases = Literal["SKC", "NKC", "AUT", "SCK"]


class AutocompleteContext(BaseModel):
    query: str
    field: str
    subfield: str
    limit: int = 20
    bases: list[AnakonOpendataBases]


class AutocompleteSuggestion(BaseModel):
    value: str
    count: int


class AutocompletePersonContext(BaseModel):
    query: str
    limit: int = 20


class AutocompleteResponse(BaseModel):
    query: str
    field: str
    subfield: str
    suggestions: list[AutocompleteSuggestion]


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
