from pydantic import BaseModel, Field, model_validator
from enum import Enum
from typing import Optional, List, Dict
import uuid
from shared.models.domain.bibliography_extraction import BibliographyRecord


class PolicyFlag(str, Enum):
    MULTIPLE_MAIN_CREATORS_DETECTED = "MULTIPLE_MAIN_CREATORS_DETECTED"
    PSEUDONYM_SERIES_PATTERN = "PSEUDONYM_SERIES_PATTERN"
    AUTHOR_NOT_IN_AUTHORITY_FILE = "AUTHOR_NOT_IN_AUTHORITY_FILE"
    AMBIGUOUS_FORM_OF_NAME = "AMBIGUOUS_FORM_OF_NAME"
    DATES_MISSING = "DATES_MISSING"
    NON_LATIN_NEEDS_TRANSLITERATION = "NON_LATIN_NEEDS_TRANSLITERATION"


class Stage(str, Enum):
    DRAFT = "draft"
    MATCHED = "matched"
    VALIDATED = "validated"
    READY = "ready"


class StepKind(str, Enum):
    EXTRACTION = "extraction"
    ASSIGNMENT = "assignment"
    OCR = "ocr"
    DISAMBIGUATION = "disambiguation"
    NORMALIZATION = "normalization"
    AUTHORITY_SEARCH = "authority_search"
    AUTHORITY_MATCH = "authority_match"
    DEDUP_SEARCH = "dedup_search"
    DEDUP_MATCH = "dedup_match"
    TRANSLITERATION = "transliteration"
    HUMAN_EDIT = "human_edit"


class Role(str, Enum):
    AUTHOR = "aut"
    COMPILER = "com"
    TRANSLATOR = "trl"
    EDITOR = "edt"
    ILLUSTRATOR = "ill"
    PRINTER = "prt"


# _____________ MARC _____________________
class MarcSubfield(BaseModel):
    code: str
    value: str


class MarcFieldValue(BaseModel):
    ind1: Optional[str] = None
    ind2: Optional[str] = None
    subfields: List[MarcSubfield] = Field(default_factory=list)


class Person(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    authority_id: Optional[str] = None
    name: str
    roles: list[Role] = Field(default_factory=list)


class Step(BaseModel):
    kind: StepKind
    description: str


class FeatureValue(BaseModel):
    value: float | int | bool
    source: Optional[str] = None
    step_id: Optional[str] = None


class MARCFieldCandidate(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    is_extracted: bool = False
    marc_representation: MarcFieldValue
    scoring_features: Dict[str, FeatureValue] = Field(default_factory=dict)
    provenance: List[Step]
    score: float


class Marc008Field(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    # Positions 00-05: Date entered (YYMMDD) - usually auto-generated
    date_entered: Optional[str] = None

    # Position 06: Type of date/Publication status
    # Common values: 's'=single date, 'e'=detailed date, 'm'=multiple dates, 'r'=reprint/reissue,
    # 't'=publication and copyright dates, 'q'=questionable date, 'n'=unknown dates
    date_type: Optional[str] = None

    # Positions 07-10: Date 1 (publication date)
    # Use 'u' for unknown digits, 9999 for ongoing publications
    date1: Optional[str] = None

    # Positions 11-14: Date 2 (ending date for serials, etc.)
    # Use 'u' for unknown digits, 9999 for ongoing publications
    date2: Optional[str] = None

    # Positions 15-17: Place of publication (country code)
    # 2-3 character country code, use current codes regardless of publication year
    # Examples: 'xr'=Czech Republic, 'xxu'=USA, 'xx'=unknown
    place_of_publication: Optional[str] = None

    # Positions 18-21: Illustrations (up to 4 codes)
    # ' '=none, 'a'=illustrations, 'b'=maps, 'c'=portraits, 'd'=charts, 'f'=plates/plans,
    # 'o'=photographs, 'g'=music, 'h'=facsimiles, 'i'=coats of arms, etc.
    illustrations: Optional[str] = None

    # Position 22: Target audience
    # ' '=unknown, 'a'=preschool, 'b'=primary, 'c'=pre-adolescent, 'd'=adolescent,
    # 'e'=adult, 'f'=specialized, 'g'=general, 'i'=juvenile
    target_audience: Optional[str] = None

    # Position 23: Form of item
    # ' '=none specified, 'a'=microfilm, 'b'=microfiche, 'd'=large print, 'f'=braille,
    # 'o'=online, 's'=electronic, 'r'=regular print reproduction
    form_of_item: Optional[str] = None

    # Positions 24-27: Nature of contents (up to 4 codes)
    # ' '=no specified, 'a'=abstracts/summaries, 'b'=bibliographies, 'c'=catalogs,
    # 'd'=dictionaries, 'e'=encyclopedias, 'f'=handbooks, 'i'=indexes, 'l'=legislation,
    # 'm'=theses, 'p'=programmed texts, 's'=statistics, 'y'=yearbooks, '6'=comics, etc.
    nature_of_contents: Optional[str] = None

    # Position 28: Government publication
    # ' '=not a government publication, 'f'=federal/national, 's'=state/regional,
    # 'l'=local, 'i'=international, 'o'=government publication-level undetermined
    government_publication: Optional[str] = None

    # Position 29: Conference publication
    # '0'=not a conference publication, '1'=conference publication
    conference_publication: Optional[str] = None

    # Position 30: Festschrift
    # '0'=not a festschrift, '1'=festschrift
    festschrift: Optional[str] = None

    # Position 31: Index
    # '0'=no index, '1'=index present
    index: Optional[str] = None

    # Position 32: Undefined
    # Always ' ' (space)

    # Position 33: Literary form
    # '0'=not fiction, '1'=fiction, 'c'=comic strips, 'd'=dramas, 'e'=essays,
    # 'f'=novels, 'h'=humor/satires, 'i'=letters, 'j'=short stories, 'm'=mixed forms,
    # 'p'=poetry, 's'=speeches, 'u'=unknown
    literary_form: Optional[str] = None

    # Position 34: Biography
    # ' '=no biographical material, 'a'=autobiography, 'b'=individual biography,
    # 'c'=collective biography, 'd'=contains biographical information
    biography: Optional[str] = None

    # Positions 35-37: Language code (3 characters)
    # Use 3-character language codes (e.g., 'cze', 'eng', 'ger')
    language: Optional[str] = None

    # Position 38: Modified record
    # ' '=not modified, 'd'=dashed-on information omitted, 'o'=completely romanized,
    # 'r'=completely romanized/printed cards romanized, 's'=shortened, 'x'=missing characters
    modified_record: Optional[str] = None

    # Position 39: Cataloging source
    # ' '=national bibliographic agency, 'c'=cooperative cataloging program,
    # 'd'=other, 'u'=unknown
    cataloging_source: Optional[str] = None

    # Full 40-character string for complete control (alternative to individual fields)
    raw_008: Optional[str] = None

    # Provenance tracking
    provenance: List[Step] = Field(default_factory=list)
    stage: Stage = Stage.DRAFT

    def build_008_string(self) -> str:
        """Build the complete 40-character 008 field string according to MARC 21 rules."""
        if self.raw_008 and len(self.raw_008) == 40:
            return self.raw_008

        # Start with spaces as default
        field_008 = [" "] * 40

        # Positions 00-05: Date entered (YYMMDD)
        if self.date_entered and len(self.date_entered) == 6:
            field_008[0:6] = list(self.date_entered)
        else:
            # Use current date if not specified
            from datetime import datetime

            current_date = datetime.now().strftime("%y%m%d")
            field_008[0:6] = list(current_date)

        # Position 06: Type of date/Publication status
        field_008[6] = self.date_type or "s"  # Default to single date

        # Positions 07-10: Date 1
        if self.date1 and len(self.date1) == 4:
            field_008[7:11] = list(self.date1)
        else:
            field_008[7:11] = ["u", "u", "u", "u"]  # Unknown date

        # Positions 11-14: Date 2
        if self.date2 and len(self.date2) == 4:
            field_008[11:15] = list(self.date2)
        else:
            field_008[11:15] = [" ", " ", " ", " "]  # No second date

        # Positions 15-17: Place of publication
        if self.place_of_publication:
            place_code = self.place_of_publication.ljust(3)[
                :3
            ]  # Pad or truncate to 3 chars
            field_008[15:18] = list(place_code)
        else:
            field_008[15:18] = ["x", "x", " "]  # Unknown place

        # Positions 18-21: Illustrations
        if self.illustrations:
            ill_codes = (self.illustrations + "    ")[
                :4
            ]  # Pad to 4 chars, truncate if longer
            field_008[18:22] = list(ill_codes)

        # Position 22: Target audience
        field_008[22] = self.target_audience or " "

        # Position 23: Form of item
        field_008[23] = self.form_of_item or " "

        # Positions 24-27: Nature of contents
        if self.nature_of_contents:
            content_codes = (self.nature_of_contents + "    ")[:4]  # Pad to 4 chars
            field_008[24:28] = list(content_codes)

        # Position 28: Government publication
        field_008[28] = self.government_publication or " "

        # Position 29: Conference publication
        field_008[29] = self.conference_publication or "0"

        # Position 30: Festschrift
        field_008[30] = self.festschrift or "0"

        # Position 31: Index
        field_008[31] = self.index or "0"

        # Position 32: Undefined (always space)
        field_008[32] = " "

        # Position 33: Literary form
        field_008[33] = self.literary_form or "0"  # Default to non-fiction

        # Position 34: Biography
        field_008[34] = self.biography or " "

        # Positions 35-37: Language
        if self.language and len(self.language) == 3:
            field_008[35:38] = list(self.language)
        else:
            field_008[35:38] = ["u", "n", "d"]  # Undetermined language

        # Position 38: Modified record
        field_008[38] = self.modified_record or " "

        # Position 39: Cataloging source
        field_008[39] = self.cataloging_source or " "  # National bibliographic agency

        return "".join(field_008)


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
    field_008: Optional[Marc008Field] = None

    @model_validator(mode="after")
    def check_non_repeatable_fields(self) -> "WorkflowContext":
        for tag, field_list in self.fields.items():
            for field in field_list:
                if not field.repeatable and len(field_list) > 1:
                    raise ValueError(
                        f"MARC field {tag} is non-repeatable but has {len(field_list)} entries."
                    )
        return self
