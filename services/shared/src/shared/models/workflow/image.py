from pydantic import BaseModel, Field
from typing import Literal, Optional


all_categories = [
    "TitlePage",
    "Table",
    "TableOfContents",
    "Index",
    "Jacket",
    "FrontEndSheet",
    "FrontCover",
    "BackEndSheet",
    "BackCover",
    "Blank",
    "SheetMusic",
    "Advertisement",
    "Map",
    "FrontJacket",
    "FlyLeaf",
    "ListOfIllustrations",
    "Illustration",
    "Spine",
    "CalibrationTable",
    "Cover",
    "Edge",
    "ListOfTables",
    "FrontEndPaper",
    "BackEndPaper",
    "ListOfMaps",
    "Bibliography",
    "CustomInclude",
    "Frontispiece",
    "Errata",
    "FragmentsOfBookbinding",
    "BackEndPaper",
    "FrontEndPaper",
    "Preface",
    "Abstract",
    "Dedication",
    "Imprimatur",
    "Impressum",
    "Obituary",
    "Appendix",
    "NormalPage",
]


class BookImagesClassificationList(BaseModel):
    image_classification: list[
        Literal[
            "TitlePage",
            "TableOfContents",
            "FrontCover",
            "BackCover",
            "Impressum",
            "EndPage",
            "Unknown",
        ]
    ] = Field(
        ...,
        description="List of identified image types in order of input.",
    )


class BookImage(BaseModel):
    image_id: str
    page_type: Optional[
        Literal[
            "TitlePage",
            "TableOfContents",
            "FrontCover",
            "BackCover",
            "Impressum",
            "EndPage",
            "Unknown",
        ]
    ] = None


class BookImagesClassification(BaseModel):
    bucket: str = Field(
        ...,
        description="The storage bucket where the book images are stored.",
    )
    images: list[BookImage] = Field(
        ...,
        description="List of book pages with their identified types.",
    )
