from typing import Literal
from pydantic import BaseModel, Field


class PhysicalDescriptionLLM(BaseModel):
    last_page_number: int | None = Field(
        ...,
        description="The page number extracted from the last numbered page.",
    )
    pagination_type: Literal["arabic", "roman", "mixed"] | None = Field(
        ...,
        description="The type of pagination used on the last numbered page.",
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
