from pydantic import BaseModel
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
