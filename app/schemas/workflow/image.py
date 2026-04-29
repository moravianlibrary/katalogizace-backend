from pydantic import BaseModel, Field, field_validator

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

LLM_ALLOWED_CATEGORIES: set[ImageCategory] = {
    ImageCategory.TITLE_PAGE,
    ImageCategory.TABLE_OF_CONTENTS,
    ImageCategory.FRONT_COVER,
    ImageCategory.BACK_COVER,
    ImageCategory.IMPRESSUM,
    ImageCategory.LAST_PAGE_ARABIC,
    ImageCategory.LAST_PAGE_ROMAN,
    ImageCategory.INDEX,
    ImageCategory.MAP,
    ImageCategory.UNKNOWN,
}


class BookImagesClassificationLLMList(BaseModel):
    # does not include fiducial because it is assigned separately
    image_classification: list[list[ImageCategory]] = Field(
        ...,
        description="List of identified image types in order of input.",
    )

    @field_validator("image_classification")
    @classmethod
    def only_llm_allowed_categories(
        cls, value: list[list[ImageCategory]]
    ) -> list[list[ImageCategory]]:
        invalid = [
            category
            for categories in value
            for category in categories
            if category not in LLM_ALLOWED_CATEGORIES
        ]
        if invalid:
            invalid_values = ", ".join(sorted({category.value for category in invalid}))
            raise ValueError(
                f"Unsupported LLM classification categories: {invalid_values}"
            )
        return value


class BookImagesClassificationList(BaseModel):
    image_classification: list[list[ImageCategory]] = Field(
        ...,
        description="List of identified image types in order of input.",
    )


class BookImage(BaseModel):
    image_id: int
    page_categories: list[ImageCategory] = Field(default_factory=list)
