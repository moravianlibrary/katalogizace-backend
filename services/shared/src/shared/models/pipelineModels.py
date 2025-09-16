from pydantic import BaseModel, Field
from enum import Enum
from typing import Optional, List, Dict, Any, Union
from datetime import datetime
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


class MarcSubfield(BaseModel):
    code: str
    value: str


class MarcFieldValue(BaseModel):
    ind1: Optional[str] = None
    ind2: Optional[str] = None
    subfields: List[MarcSubfield] = Field(default_factory=list)


class PersonNameSemantic(BaseModel):
    name_text: str  # The original text, e.g., "ADAM BLADE"
    authorized_form: Optional[str] = None  # e.g., "Blade, Adam"
    dates: Optional[str] = None
    role: Optional[str] = None  # e.g., "author", "illustrator"


class TitleSemantic(BaseModel):
    title: str
    subtitle: Optional[str] = None
    part_number: Optional[str] = None
    part_name: Optional[str] = None


class PublicationSemantic(BaseModel):
    place: str
    publisher: str
    year: str


class Stage(str, Enum):
    DRAFT = "draft"
    MATCHED = "matched"
    VALIDATED = "validated"
    READY = "ready"


class Evidence(BaseModel):
    label: str
    kind: EvidenceKind
    ref: str
    excerpt: Optional[str] = None


class Step(BaseModel):
    id: str
    kind: StepKind
    agent: str  # "vLLM-OCR", "deduplication_script"
    started_at: datetime
    finished_at: datetime
    inputs: Dict[str, Any] = Field(default_factory=dict)
    outputs: Dict[str, Any] = Field(default_factory=dict)
    evidence: List[Evidence] = Field(default_factory=list)


class MARCFieldCandidate(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    ind1: Optional[str] = None
    ind2: Optional[str] = None
    subfields: List[MarcSubfield] = Field(default_factory=list)
    semantic_data: Union[
        PersonNameSemantic, TitleSemantic, PublicationSemantic, Dict[str, Any]
    ]
    marc_representation: MarcFieldValue
    provenance: List[Step]
    confidence: float


class Field(BaseModel):
    marc_code: int
    human_description: str
    repeatable: bool
    stage: Stage
    candidates: List[MARCFieldCandidate]

    selected_candidate_id: Optional[str] = None
    flags: List[PolicyFlag] = Field(default_factory=list)
    # validated_value: Optional[MARCFieldCandidate] = None # The final value after human review.
    # This could be one of the candidates or a completely new / edited one


class DataPipeline(BaseModel):
    book_id: str
    created_at: datetime
    ocr_text: str
    extracted_bibliography: BibliographyRecord
    fields: List[Field]
    image_refs: List[str]
