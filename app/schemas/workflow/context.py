from pydantic import BaseModel, Field, model_validator
from typing import List, Dict, Optional
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.MARC.fields import MARCDataField, MARC008Field, MARCControlField
from app.schemas.catalogues.authority import ResponsiblePerson
from app.schemas.workflow.image import BookImage
from app.schemas.workflow.physical_description import PhysicalDescription


class WorkflowContext(BaseModel):
    book_id: int
    images: List[BookImage] = Field(default_factory=list)

    normalized_title: Optional[str] = None
    normalized_subtitle: Optional[str] = None
    normalized_original_title: Optional[str] = None

    physical_description: Optional[PhysicalDescription] = None
    responsible_persons: List[ResponsiblePerson] = Field(default_factory=list)
    raw_ocr_text: str = ""
    raw_extracted_bibliography: BibliographyRecord

    control_fields: Dict[str, list[MARCControlField]] = Field(default_factory=dict)
    fields: Dict[str, list[MARCDataField]] = Field(default_factory=dict)
    field_008: Optional[MARC008Field] = None

    @model_validator(mode="after")
    def check_non_repeatable_fields(self) -> "WorkflowContext":
        for tag, field_list in self.fields.items():
            for field in field_list:
                if (
                    isinstance(field, MARCDataField)
                    and not field.repeatable
                    and len(field_list) > 1
                ):
                    raise ValueError(
                        f"MARC field {tag} is non-repeatable but has {len(field_list)} entries."
                    )
        return self
