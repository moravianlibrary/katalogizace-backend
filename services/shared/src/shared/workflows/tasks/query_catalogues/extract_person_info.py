"""
Extract person information from MARC authority records.

This module provides functions to parse MARC authority records (AUT)
and extract structured person information including names, dates, places,
occupation, and biographical data.
"""

import re
import logging
from typing import Optional, List, Dict, Any, Tuple
from shared.models.catalogues.authority import PersonRecord
from shared.models.marc.records import (
    ExistingMarcRecord,
    ExistingMarcRecordNormalField,
)

logger = logging.getLogger(__name__)

YEAR_PATTERN = re.compile(r"\d{4}")


def get_special_field(record: ExistingMarcRecord, tag: str) -> Optional[str]:
    """Get value from a special (control) field."""
    for field in record.special_fields:
        if field.tag == tag:
            return field.value
    return None


def get_normal_fields(
    record: ExistingMarcRecord, tag: str
) -> List[ExistingMarcRecordNormalField]:
    """Get all normal (data) fields matching a tag."""
    return [field for field in record.normal_fields if field.tag == tag]


def get_first_normal_field(
    record: ExistingMarcRecord, tag: str
) -> Optional[ExistingMarcRecordNormalField]:
    """Get the first normal field matching a tag."""
    fields = get_normal_fields(record, tag)
    return fields[0] if fields else None


def get_subfield_values(field: ExistingMarcRecordNormalField, code: str) -> List[str]:
    """Extract all subfield values for a given code."""
    return [sf.value for sf in field.subfields if sf.code == code]


def get_first_subfield(
    field: ExistingMarcRecordNormalField, code: str
) -> Optional[str]:
    """Get the first subfield value for a given code."""
    values = get_subfield_values(field, code)
    return values[0] if values else None


def extract_year_from_string(text: str) -> Optional[str]:
    """Extract a 4-digit year from a string."""
    match = YEAR_PATTERN.search(text)
    return match.group() if match else None


def extract_identity_fields(
    record: ExistingMarcRecord,
) -> Tuple[str, str, List[Dict[str, str]]]:
    """
    Extract basic identity fields: 001, 003, 024, 035.

    Returns:
        Tuple of (record_id, record_source, other_ids)
    """
    record_id = get_special_field(record, "001") or "unknown"
    record_source = get_special_field(record, "003") or "unknown"

    other_ids: List[Dict[str, str]] = []

    for field in get_normal_fields(record, "024"):
        id_values = get_subfield_values(field, "a")
        source = get_first_subfield(field, "2") or "unknown"
        for value in id_values:
            other_ids.append({"type": source, "value": value})

    for field in get_normal_fields(record, "035"):
        id_values = get_subfield_values(field, "a")
        for value in id_values:
            other_ids.append({"type": "035", "value": value})

    logger.debug(f"Extracted identity: {record_id} with {len(other_ids)} other IDs")
    return record_id, record_source, other_ids


def extract_authorized_name(record: ExistingMarcRecord) -> Dict[str, Optional[str]]:
    """
    Extract authorized name from field 100.

    Returns dict with keys: a (name), q (fuller form), d (dates),
    c (titles/qualifiers), 0 (authority ID), 7 (control number)
    """
    field_100 = get_first_normal_field(record, "100")
    if not field_100:
        logger.warning("No 100 field found in authority record")
        return {"a": None, "q": None, "d": None, "c": None, "0": None, "7": None}

    name_data = {
        "a": get_first_subfield(field_100, "a"),  # Personal name
        "q": get_first_subfield(field_100, "q"),  # Fuller form of name
        "d": get_first_subfield(field_100, "d"),  # Dates
        "c": get_first_subfield(field_100, "c"),  # Titles/qualifiers
        "0": get_first_subfield(field_100, "0"),  # Authority record control number
        "7": get_first_subfield(field_100, "7"),  # Control subfield
    }

    logger.debug(f"Extracted authorized name: {name_data['a']}")
    return name_data


def extract_dates(
    record: ExistingMarcRecord, authorized_name_d: Optional[str]
) -> Dict[str, Optional[str]]:
    """
    Extract birth and death dates from field 046, with fallback to 100$d.

    Args:
        record: The MARC record
        authorized_name_d: The $d subfield from 100 (e.g., "1812-1870")

    Returns:
        Dict with 'birth' and 'death' keys
    """
    birth: Optional[str] = None
    death: Optional[str] = None

    field_046 = get_first_normal_field(record, "046")
    if field_046:
        birth_subfield = get_first_subfield(field_046, "f")  # Birth date
        if birth_subfield:
            birth = extract_year_from_string(birth_subfield)

        death_subfield = get_first_subfield(field_046, "g")  # Death date
        if death_subfield:
            death = extract_year_from_string(death_subfield)

    if (not birth or not death) and authorized_name_d and "-" in authorized_name_d:
        parts = authorized_name_d.split("-", 1)
        if not birth and parts[0].strip():
            birth = extract_year_from_string(parts[0].strip())
        if not death and len(parts) > 1 and parts[1].strip():
            death = extract_year_from_string(parts[1].strip())

    logger.debug(f"Extracted dates: birth={birth}, death={death}")
    return {"birth": birth, "death": death}


def extract_places(record: ExistingMarcRecord) -> Dict[str, Any]:
    """
    Extract place information from field 370.

    Returns dict with keys: birth, death, country, residence, other
    """
    places = {
        "birth": None,  # 370$a - Place of birth
        "death": None,  # 370$b - Place of death
        "country": [],  # 370$c - Associated country
        "residence": [],  # 370$e - Place of residence
        "other": [],  # 370$f - Other associated place
    }

    for field in get_normal_fields(record, "370"):
        birth_vals = get_subfield_values(field, "a")
        if birth_vals and not places["birth"]:
            places["birth"] = birth_vals[0]  # Take first value

        death_vals = get_subfield_values(field, "b")
        if death_vals and not places["death"]:
            places["death"] = death_vals[0]

        places["country"].extend(get_subfield_values(field, "c"))
        places["residence"].extend(get_subfield_values(field, "e"))
        places["other"].extend(get_subfield_values(field, "f"))

    logger.debug(
        f"Extracted places: birth={places['birth']}, "
        f"{len(places['country'])} countries, {len(places['residence'])} residences"
    )
    return places


def extract_demographics(record: ExistingMarcRecord) -> Dict[str, Any]:
    """
    Extract demographic information: occupation, field of activity, languages, gender.

    Returns dict with keys: occupation, field_of_activity, languages, gender
    """
    # 374 - Occupation
    occupation = []
    for field in get_normal_fields(record, "374"):
        occupation.extend(get_subfield_values(field, "a"))

    # 372 - Field of activity
    field_of_activity = []
    for field in get_normal_fields(record, "372"):
        field_of_activity.extend(get_subfield_values(field, "a"))

    # 377 - Associated language
    languages = []
    for field in get_normal_fields(record, "377"):
        languages.extend(get_subfield_values(field, "a"))

    # 375 - Gender
    gender: Optional[str] = None
    field_375 = get_first_normal_field(record, "375")
    if field_375:
        gender = get_first_subfield(field_375, "a")

    logger.debug(
        f"Extracted demographics: {len(occupation)} occupations, "
        f"{len(field_of_activity)} fields, {len(languages)} languages, gender={gender}"
    )
    return {
        "occupation": occupation,
        "field_of_activity": field_of_activity,
        "languages": languages,
        "gender": gender,
    }


def extract_name_bundle(
    field: ExistingMarcRecordNormalField,
) -> Dict[str, Optional[str]]:
    """
    Extract common name subfields from a field (used for 400, 500).

    Returns dict with keys: a, q, d, 0, 1
    """
    return {
        "a": get_first_subfield(field, "a"),  # Name
        "q": get_first_subfield(field, "q"),  # Fuller form
        "d": get_first_subfield(field, "d"),  # Dates
        "0": get_first_subfield(field, "0"),  # Authority ID
        "1": get_first_subfield(field, "1"),  # Real World Object URI
    }


def extract_name_variants(record: ExistingMarcRecord) -> List[Dict[str, Optional[str]]]:
    """
    Extract name variants from field 400.
    """
    variants = []
    for field in get_normal_fields(record, "400"):
        variants.append(extract_name_bundle(field))

    return variants


def extract_related_identities(
    record: ExistingMarcRecord,
) -> List[Dict[str, Optional[str]]]:
    """
    Extract related identities from field 500.
    """
    related = []
    for field in get_normal_fields(record, "500"):
        related.append(extract_name_bundle(field))

    return related


def extract_biographical_notes(record: ExistingMarcRecord) -> List[str]:
    """
    Extract biographical notes from field 678.
    """
    notes = []
    for field in get_normal_fields(record, "678"):
        notes.extend(get_subfield_values(field, "a"))

    return notes


def extract_sources(record: ExistingMarcRecord) -> List[str]:
    """
    Extract source information from field 670.

    Combines $a (citation) and $b (information found) when both present.
    """
    sources = []
    for field in get_normal_fields(record, "670"):
        citation = get_subfield_values(field, "a")
        info_found = get_subfield_values(field, "b")

        if citation and info_found:
            sources.append(f"{citation[0]} — {info_found[0]}")
        elif citation:
            sources.extend(citation)
        elif info_found:
            sources.extend(info_found)

    return sources


def extract_external_links(record: ExistingMarcRecord) -> List[str]:
    """
    Extract external URLs from field 856.
    """
    links = []
    for field in get_normal_fields(record, "856"):
        links.extend(get_subfield_values(field, "u"))

    return links


def extract_person_info(
    marc_record: ExistingMarcRecord, record_source: str
) -> PersonRecord:
    """
    Extract useful info about a person from a MARC authority record.

    Args:
        marc_record: The authority record in ExistingMarcRecord format
        record_source: Source identifier (e.g., "AUT", "LC")

    Returns:
        PersonRecord with all extracted information

    Example:
        >>> record = ExistingMarcRecord(...)
        >>> person = extract_person_info(record, "AUT")
        >>> print(person.name_field.a)
        'Dickens, Charles,'
    """
    logger.info(
        f"Extracting person info from {record_source} record: {marc_record.record_id}"
    )

    record_id, _, other_ids = extract_identity_fields(marc_record)
    authorized_name = extract_authorized_name(marc_record)
    dates = extract_dates(marc_record, authorized_name.get("d"))
    places = extract_places(marc_record)
    demographics = extract_demographics(marc_record)
    variants = extract_name_variants(marc_record)
    related_identities = extract_related_identities(marc_record)
    notes_bio = extract_biographical_notes(marc_record)
    sources = extract_sources(marc_record)
    external_links = extract_external_links(marc_record)

    person_dict = {
        "record_id": record_id,
        "record_source": record_source,
        "name_field": authorized_name,
        "dates": dates,
        "places": places,
        "occupation": demographics["occupation"],
        "field_of_activity": demographics["field_of_activity"],
        "languages": demographics["languages"],
        "gender": demographics["gender"],
        "variants": variants,
        "related_identities": related_identities,
        "notes_bio": notes_bio,
        "sources": sources,
        "external_links": external_links,
    }

    person_record = PersonRecord.model_validate(person_dict)
    return person_record
