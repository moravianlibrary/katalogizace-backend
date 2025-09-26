from pydantic import BaseModel, Field, model_validator
from enum import Enum
from typing import Optional, List, Dict, Any
import uuid
from .assign_bib_info import BibliographyRecord


class PolicyFlag(str, Enum):
    MULTIPLE_MAIN_CREATORS_DETECTED = "MULTIPLE_MAIN_CREATORS_DETECTED"
    PSEUDONYM_SERIES_PATTERN = "PSEUDONYM_SERIES_PATTERN"
    AUTHOR_NOT_IN_AUTHORITY_FILE = "AUTHOR_NOT_IN_AUTHORITY_FILE"
    AMBIGUOUS_FORM_OF_NAME = "AMBIGUOUS_FORM_OF_NAME"
    DATES_MISSING = "DATES_MISSING"
    NON_LATIN_NEEDS_TRANSLITERATION = "NON_LATIN_NEEDS_TRANSLITERATION"


class EvidenceKind(str, Enum):
    PAGE_IMAGE = "page_image"
    OCR_TEXT = "ocr_text"
    TEXT_SNIPPET = "text_snippet"
    AUTHORITY = "authority"
    URL = "url"


class Stage(str, Enum):
    DRAFT = "draft"
    MATCHED = "matched"
    VALIDATED = "validated"
    READY = "ready"


class StepKind(str, Enum):
    EXTRACTION = "extraction"
    OCR = "ocr"
    NORMALIZATION = "normalization"
    AUTHORITY_SEARCH = "authority_search"
    AUTHORITY_MATCH = "authority_match"
    DEDUP_SEARCH = "dedup_search"
    DEDUP_MATCH = "dedup_match"
    TRANSLITERATION = "transliteration"
    HUMAN_EDIT = "human_edit"


class Role(str, Enum):
    author = "aut"
    compiler = "com"
    translator = "trl"
    editor = "edt"
    illustrator = "ill"
    printer = "prt"


# _____________ MARC _____________________
class MarcSubfield(BaseModel):
    code: str
    value: str


class MarcFieldValue(BaseModel):
    ind1: Optional[str] = None
    ind2: Optional[str] = None
    subfields: List[MarcSubfield] = Field(default_factory=list)


class Evidence(BaseModel):
    label: str
    kind: EvidenceKind
    # ref: List[str]
    # excerpt: Optional[str] = None


class Person(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    authority_id: Optional[str] = None
    name: str
    roles: list[Role] = Field(default_factory=list)


class Step(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    kind: StepKind
    agent: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    outputs: Optional[Dict[str, Any]] = None
    evidence: List[Evidence] = Field(default_factory=list)


class FeatureValue(BaseModel):
    value: float | int | bool
    source: Optional[str] = None
    step_id: Optional[str] = None


class MARCFieldCandidate(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    marc_representation: MarcFieldValue
    scoring_features: Dict[str, FeatureValue] = Field(default_factory=dict)
    provenance: List[Step]
    score: float


class MarcField(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    marc_code: str
    repeatable: bool
    stage: Stage
    candidates: List[MARCFieldCandidate]

    selected_candidate_id: Optional[str] = None
    flags: List[PolicyFlag] = Field(default_factory=list)


class WorkflowContext(BaseModel):
    book_id: str
    image_refs: List[str]

    responsible_persons: List[Person] = Field(default_factory=list)
    raw_ocr_text: str = ""
    raw_extracted_bibliography: BibliographyRecord

    fields: Dict[str, list[MarcField]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_non_repeatable_fields(self) -> "WorkflowContext":
        for tag, field_list in self.fields.items():
            for field in field_list:
                if not field.repeatable and len(field_list) > 1:
                    raise ValueError(
                        f"MARC field {tag} is non-repeatable but has {len(field_list)} entries."
                    )
        return self
