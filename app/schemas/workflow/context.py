from app.schemas.workflow.title_normalization import TitleNormalization
from pydantic import BaseModel, Field, model_validator
from typing import List
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.MARC.fields import MARCDataField, MARC008Field, MARCControlField
from app.schemas.catalogues.authority import ResponsiblePerson
from app.schemas.workflow.image import BookImage
from app.schemas.workflow.physical_description import PhysicalDescription
from app.schemas.book import BookRecord


class WorkflowContext(BaseModel):
    book_id: int
    images: List[BookImage] = Field(default_factory=list)
    needs_transliteration: bool = False

    normalized_title_info: TitleNormalization | None = None

    physical_description: PhysicalDescription | None = None
    responsible_persons: list[ResponsiblePerson] = Field(default_factory=list)
    raw_extracted_bibliography: BibliographyRecord

    control_fields: dict[str, list[MARCControlField]] = Field(default_factory=dict)
    data_fields: dict[str, list[MARCDataField]] = Field(default_factory=dict)
    field_008: MARC008Field | None = None

    def reset(self):
        self.field_008 = None
        self.data_fields = dict()
        self.control_fields = dict()
        self.responsible_persons = []
        self.normalized_title_info = None
        self.needs_transliteration = False

    @model_validator(mode="after")
    def check_non_repeatable_fields(self) -> "WorkflowContext":
        for tag, field_list in self.data_fields.items():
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


class BookWorkflowInput(BookRecord):
    crop: bool = True
