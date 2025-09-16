from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List


class MarcSubfield(BaseModel):
    code: str
    value: str


class Stage(str, Enum):
    DRAFT = "draft"  # just extraction
    MATCHED = "matched"  # authority candidates scored
    VALIDATED = "validated"  # policy/consistency checks done
    READY = "ready"  # final 100 chosen


class Evidence(BaseModel):
    label: str
    kind: str  # "page_image" | "text_snippet" | "authority" | "url"
    ref: str
    excerpt: Optional[str] = None


class Step(BaseModel):
    id: str
    kind: str  # "extraction" | "authority_search" | ...
    started_at: str
    finished_at: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    outputs: Dict[str, Any] = Field(default_factory=dict)
    evidence: List[Evidence] = Field(default_factory=list)
