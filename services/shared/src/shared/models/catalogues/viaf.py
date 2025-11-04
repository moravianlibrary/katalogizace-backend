from pydantic import BaseModel, Field
from .authority import NameField, LifeDates


class ViafPersonRecord(BaseModel):
    viaf_record_id: str
    authority_ids: dict[str, str] = Field(default_factory=dict)
    name_field: NameField
    dates: LifeDates
