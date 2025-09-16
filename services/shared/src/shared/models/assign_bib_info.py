from pydantic import BaseModel
from typing import Optional
from .general import TaskOutput


class BibliographyRecord(BaseModel):
    title: Optional[str] = None
    subtitle: Optional[str] = None
    author: Optional[str] = None

    place_of_publishing: Optional[str] = None
    year_of_publishing: Optional[int] = None
    edition: Optional[str] = None
    series: Optional[str] = None
    publisher: Optional[str] = None

    translator: Optional[str] = None
    illustrator: Optional[str] = None
    editor: Optional[str] = None
    printer: Optional[str] = None

    number_of_pages: Optional[int] = None
    language: Optional[str] = None
    translated_from: Optional[str] = None

    isbn: Optional[str] = None


class AssignBibInfoOutput(TaskOutput):
    result: Optional[BibliographyRecord]
