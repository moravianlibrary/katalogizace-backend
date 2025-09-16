from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from .workflow import MarcSubfield
from .extraction import BibliographyRecord
from .workflow import Stage, Step


class Marc100(BaseModel):
    ind1: str  # "0" | "1" | "3"
    ind2: str = " "
    subfields: List[MarcSubfield]


class AuthorityCandidate(BaseModel):
    id: str
    a: str
    b: Optional[str] = None
    d: Optional[str] = None
    q: Optional[str] = None
    seven: Optional[str] = None
    score: float
    preview_100: Marc100
    why: List[str] = []


class AuthorDataPipeline(BaseModel):
    bibliography: BibliographyRecord
    stage: Stage = Stage.DRAFT
    provenance: List[Step] = Field(default_factory=list)
    # filled after search/match
    candidates: List[AuthorityCandidate] = Field(default_factory=list)

    # set only at finalization
    final_marc_100: Optional[Marc100] = None
    search_keys: Dict[str, Optional[str]] = Field(default_factory=dict)
    policy_flags: List[str] = Field(default_factory=list)
