from typing import Literal
from pydantic import BaseModel, Field


class PhysicalDescription(BaseModel):
    last_page_number: int = Field(
        ...,
        description="The page number extracted from the last numbered page.",
    )
    pagination_type: Literal["arabic", "roman", "mixed"] = Field(
        ...,
        description="The type of pagination used on the last numbered page.",
    )
