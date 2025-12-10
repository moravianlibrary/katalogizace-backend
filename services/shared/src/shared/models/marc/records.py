from pydantic import BaseModel, Field
from typing import Optional
from shared.models.catalogues.quality import QualityScore
from shared.models.MARC.fields import MARCSubfield


class ExistingMARCRecordNormalField(BaseModel):
    tag: str
    ind1: str
    ind2: str
    subfields: list[MARCSubfield] = Field(default_factory=list)


class ExistingMARCRecordSpecialField(BaseModel):
    tag: str
    value: str


class ExistingMARCRecord(BaseModel):
    record_id: str
    leader: str
    source: str
    quality_assessment: Optional[QualityScore] = None
    special_fields: list[ExistingMARCRecordSpecialField] = Field(default_factory=list)
    normal_fields: list[ExistingMARCRecordNormalField] = Field(default_factory=list)
