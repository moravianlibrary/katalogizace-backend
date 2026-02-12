from pydantic import BaseModel, Field
from typing import Optional
from app.schemas.catalogues.quality import QualityScore
from app.schemas.MARC.fields import MARCSubfield


class ExistingMARCRecordDataField(BaseModel):
    tag: str
    ind1: str
    ind2: str
    subfields: list[MARCSubfield] = Field(default_factory=list)


class ExistingMARCRecordControlField(BaseModel):
    tag: str
    value: str


class ExistingMARCRecord(BaseModel):
    record_id: str
    leader: str
    source: str
    quality_assessment: Optional[QualityScore] = None
    control_fields: list[ExistingMARCRecordControlField] = Field(default_factory=list)
    data_fields: list[ExistingMARCRecordDataField] = Field(default_factory=list)
