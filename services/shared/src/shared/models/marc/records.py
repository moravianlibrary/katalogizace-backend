from pydantic import BaseModel, Field
from typing import Optional
from shared.models.catalogues.quality import QualityScore
from shared.models.marc.fields import MarcSubfield


class ExistingMarcRecordNormalField(BaseModel):
    tag: str
    ind1: str
    ind2: str
    subfields: list[MarcSubfield] = Field(default_factory=list)


class ExistingMarcRecordSpecialField(BaseModel):
    tag: str
    value: str


class ExistingMarcRecord(BaseModel):
    record_id: str
    leader: str
    source: str
    quality_assessment: Optional[QualityScore] = None
    special_fields: list[ExistingMarcRecordSpecialField] = Field(default_factory=list)
    normal_fields: list[ExistingMarcRecordNormalField] = Field(default_factory=list)
