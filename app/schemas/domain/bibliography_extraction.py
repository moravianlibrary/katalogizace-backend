from enum import Enum
from pydantic import BaseModel
from typing import Optional

class PrintingStyle(Enum):
    FRAKTUR = "fraktur"
    SCHWABACHER = "schwabacher"
    TEXTUR = "textur"
    ROTUNDA = "rotunda"
    ANTIQUA = "antiqua"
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


class BibliographyRecord(BaseModel):
    title: Optional[str] = None
    subtitle: Optional[str] = None
    original_title: Optional[str] = None
    original_subtitle: Optional[str] = None
    authors: Optional[list[str]] = None

    places_of_publishing: Optional[list[str]] = None
    year_of_publishing: Optional[int] = None
    edition: Optional[str] = None
    series: Optional[str] = None
    volume: Optional[str] = None
    publishers: Optional[list[str]] = None

    translators: Optional[list[str]] = None
    illustrators: Optional[list[str]] = None
    editors: Optional[list[str]] = None
    compilers: Optional[list[str]] = None
    bibliographic_antecedents: Optional[list[str]] = None

    number_of_pages: Optional[int] = None
    language: Optional[str] = None
    translated_from: Optional[str] = None

    isbn: Optional[str] = None
    printing_style: PrintingStyle | None = None
    script_system: ScriptSystem | None = None
