from typing import Literal
from pydantic import BaseModel, Field, field_validator


class PhysicalDescriptionLLM(BaseModel):
    last_page_number: int | None = Field(
        ...,
        description="The page number extracted from the last numbered page.",
    )
    pagination_type: Literal["arabic", "roman", "mixed"] | None = Field(
        ...,
        description="The type of pagination used on the last numbered page.",
    )

    @field_validator("pagination_type", mode="before")
    @classmethod
    def normalize_pagination_type(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().lower()
            if cleaned in {"", "null", "none"}:
                return None
            return cleaned
        return value


class PhysicalDescription(PhysicalDescriptionLLM):
    height: float | None = Field(
        ...,
        description="The height of the document.",
    )
    width: float | None = Field(
        ...,
        description="The width of the document.",
    )
