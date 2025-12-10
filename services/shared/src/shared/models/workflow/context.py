from pydantic import BaseModel, Field, model_validator
from typing import List, Dict, Optional
from shared.models.domain.bibliography_extraction import BibliographyRecord
from shared.models.MARC.fields import MARCField, MARC008Field, MARCSpecialField
from shared.models.catalogues.authority import ResponsiblePerson
from shared.models.workflow.image import BookImage
from shared.models.workflow.physical_description import PhysicalDescription


class WorkflowContext(BaseModel):
    book_id: str
    images: List[BookImage] = Field(default_factory=list)

    normalized_title: Optional[str] = None
    normalized_subtitle: Optional[str] = None
    normalized_original_title: Optional[str] = None

    physical_description: Optional[PhysicalDescription] = None
    responsible_persons: List[ResponsiblePerson] = Field(default_factory=list)
    raw_ocr_text: str = ""
    raw_extracted_bibliography: BibliographyRecord

    special_fields: Dict[str, list[MARCSpecialField]] = Field(default_factory=dict)
    fields: Dict[str, list[MARCField]] = Field(default_factory=dict)
    field_008: Optional[MARC008Field] = None

    @model_validator(mode="after")
    def check_non_repeatable_fields(self) -> "WorkflowContext":
        for tag, field_list in self.fields.items():
            for field in field_list:
                if (
                    isinstance(field, MARCField)
                    and not field.repeatable
                    and len(field_list) > 1
                ):
                    raise ValueError(
                        f"MARC field {tag} is non-repeatable but has {len(field_list)} entries."
                    )
        return self
