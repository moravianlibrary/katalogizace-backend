import re
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator

class PrintingStyle(Enum):
    FRAKTUR = "fraktur"
    SCHWABACHER = "schwabacher"
    TEXTUR = "textur"
    ROTUNDA = "rotunda"
    GOTICOANTIQUA = "goticoantiqua"
    GOTHIC = "gothic"
    KURRENT = "kurrent"


class ScriptSystem(Enum):
    LATIN = "latin"
    CYRILLIC = "cyrillic"
    GREEK = "greek"
    HEBREW = "hebrew"
    CHINESE = "chinese"
    JAPANESE = "japanese"
    KOREAN = "korean"


class PublishingGroup(BaseModel):
    places_of_publishing: list[str] = Field(default_factory=list)
    publisher_names: list[str] = Field(default_factory=list)
    is_manufacturer: bool = False


class PublishingInfo(BaseModel):
    groups: list[PublishingGroup] = Field(default_factory=list)
    year_of_publishing: str | None = None
    copyright_date: str | None = None


class BibliographyRecord(BaseModel):
    title: Optional[str] = None
    subtitle: Optional[str] = None
    original_title: Optional[str] = None
    original_subtitle: Optional[str] = None
    authors: list[str] = Field(default_factory=list)
    responsibility_statement: Optional[str] = None

    edition: Optional[str] = None
    edition_responsibility: Optional[str] = None
    series: Optional[str] = None
    volume: Optional[str] = None

    publishing_info: list[PublishingInfo] = Field(default_factory=list)

    translators: list[str] = Field(default_factory=list)
    illustrators: list[str] = Field(default_factory=list)
    editors: list[str] = Field(default_factory=list)
    compilers: list[str] = Field(default_factory=list)

    number_of_pages: Optional[int] = None
    language: Optional[str] = None
    translated_from: Optional[str] = None

    isbn: Optional[str] = None
    printing_style: PrintingStyle | None = None
    script_system: ScriptSystem | None = None

    @field_validator(
        "authors",
        "publishing_info",
        "translators",
        "illustrators",
        "editors",
        "compilers",
        mode="before",
    )
    @classmethod
    def none_to_empty_list(cls, value: object) -> object:
        if value is None:
            return []
        return value

    def publishing_places(self) -> list[str]:
        return [
            place
            for info in self.publishing_info
            for group in info.groups
            for place in group.places_of_publishing
            if place
        ]

    def publisher_names(self) -> list[str]:
        return [
            publisher
            for info in self.publishing_info
            for group in info.groups
            for publisher in group.publisher_names
            if publisher
        ]

    def first_year_of_publishing(self) -> int | None:
        for info in self.publishing_info:
            if info.year_of_publishing:
                match = re.search(r"\d{4}", info.year_of_publishing)
                if match:
                    return int(match.group())
        for info in self.publishing_info:
            if info.copyright_date:
                match = re.search(r"\d{4}", info.copyright_date)
                if match:
                    return int(match.group())
        return None

    def first_publication_year(self) -> int | None:
        for info in self.publishing_info:
            if info.year_of_publishing:
                match = re.search(r"\d{4}", info.year_of_publishing)
                if match:
                    return int(match.group())
        return None

    def first_copyright_year(self) -> int | None:
        for info in self.publishing_info:
            if info.copyright_date:
                match = re.search(r"\d{4}", info.copyright_date)
                if match:
                    return int(match.group())
        return None
