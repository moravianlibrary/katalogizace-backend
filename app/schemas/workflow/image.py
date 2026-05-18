from pydantic import BaseModel, Field

from app.domain.enums.image import ImageCategory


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


class BookImagesClassificationLLMList(BaseModel):
    # does not include fiducial because it is assigned separately
    image_classification: list[list[ImageCategory]] = Field(
        ...,
        description="List of identified image types in order of input.",
    )




class BookImagesClassificationList(BaseModel):
    image_classification: list[list[ImageCategory]] = Field(
        ...,
        description="List of identified image types in order of input.",
    )


class BookImage(BaseModel):
    image_id: int
    page_categories: list[ImageCategory] = Field(default_factory=list)
