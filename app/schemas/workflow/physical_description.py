from pydantic import BaseModel, Field


class PhysicalDescriptionLLM(BaseModel):
    last_page_number_arabic: int | None = Field(
        ...,
        description="The page number extracted from the last (arabic) numbered page. E.g. 398",
    )
    last_page_number_roman: str | None = Field(
        ...,
        description="The page number (string) extracted from the last roman numbered page. E.g. XXXIV"
    )



class PhysicalDescription(PhysicalDescriptionLLM):
    height: float | None = Field(
        ...,
        description="The height of the document.",
    )
    width: float | None = Field(
        ...,
        description="The width of the document.",
    )
