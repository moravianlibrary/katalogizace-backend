from pydantic import BaseModel, ConfigDict, Field
from typing import Literal, Optional
from enum import Enum


# all_categories = [
#     "TitlePage",
#     "Table",
#     "TableOfContents",
#     "Index",
#     "Jacket",
#     "FrontEndSheet",
#     "FrontCover",
#     "BackEndSheet",
#     "BackCover",
#     "Blank",
#     "SheetMusic",
#     "Advertisement",
#     "Map",
#     "FrontJacket",
#     "FlyLeaf",
#     "ListOfIllustrations",
#     "Illustration",
#     "Spine",
#     "CalibrationTable",
#     "Cover",
#     "Edge",
#     "ListOfTables",
#     "FrontEndPaper",
#     "BackEndPaper",
#     "ListOfMaps",
#     "Bibliography",
#     "CustomInclude",
#     "Frontispiece",
#     "Errata",
#     "FragmentsOfBookbinding",
#     "BackEndPaper",
#     "FrontEndPaper",
#     "Preface",
#     "Abstract",
#     "Dedication",
#     "Imprimatur",
#     "Impressum",
#     "Obituary",
#     "Appendix",
#     "NormalPage",
# ]

LLMAssignedCategories = Literal[
    "TitlePage",
    "TableOfContents",
    "FrontCover",
    "BackCover",
    "Impressum",
    "EndPage",
    # "Index",
    "Map",
    "Unknown",
]
PageTypeCategories = Literal[
    "TitlePage",
    "TableOfContents",
    "FrontCover",
    "BackCover",
    "Impressum",
    "EndPage",
    # "Index",
    "Map",
    "Article",
    "Fiducial",
    "Unknown",
]


class PageType(str, Enum):
    TITLE_PAGE = "TitlePage"
    TABLE_OF_CONTENTS = "TableOfContents"
    FRONT_COVER = "FrontCover"
    BACK_COVER = "BackCover"
    IMPRESSUM = "Impressum"
    END_PAGE = "EndPage"
    FIDUCIAL = "Fiducial"
    # INDEX = "Index"
    MAP = "Map"
    ARTICLE = "Article"
    UNKNOWN = "Unknown"


class BookImagesClassificationLLMList(BaseModel):
    # does not include fiducial because it is assigned separately
    image_classification: list[LLMAssignedCategories] = Field(
        ...,
        description="List of identified image types in order of input.",
    )


class BookImagesClassificationList(BaseModel):
    image_classification: list[PageTypeCategories] = Field(
        ...,
        description="List of identified image types in order of input.",
    )


class BookImage(BaseModel):
    image_id: int
    page_type: Optional[PageType] = None

    model_config = ConfigDict(use_enum_values=True)
