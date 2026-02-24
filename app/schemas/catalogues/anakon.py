from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

AnakonOpendataBases = Literal["SKC", "NKC", "AUT", "SCK"]


class AutoCompleteContext(BaseModel):
    query: str
    field: str
    subfield: str
    limit: int = 20
    bases: list[AnakonOpendataBases]


class AutocompleteSuggestion(BaseModel):
    value: str
    count: int


class AutocompleteResponse(BaseModel):
    query: str
    field: str
    subfield: str
    suggestions: list[AutocompleteSuggestion]


class AutoCompleteSpecificContext(BaseModel):
    query: str
    limit: int = 20
    dictionary: Literal["czenas", "eczenas"]


class Autocomplete650Suggestion(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    a: str
    id_7: str | None = Field(default=None, alias="7", serialization_alias="7")
