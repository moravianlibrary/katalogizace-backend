from typing import Any, Optional
from shared.models.marc.records import ExistingMarcRecord
from shared.models.catalogues.quality import (
    QualityScore,
)
from typing import List
import logging
from shared.workflows.tasks.query_catalogues.validators import (
    rda_monograph_quality_dict,
)
import pymarc
import xml.etree.ElementTree as ET

logger = logging.getLogger(__name__)


def convert_marc_dict_to_existing_record_model(
    record_dict: dict[str, Any],
    record_id: str,
    source: str,
    record_assessment_score: Optional[QualityScore] = None,
) -> ExistingMarcRecord:
    rec = {}
    rec["leader"] = record_dict.get("leader", "")
    rec["record_id"] = record_id
    special_fields, normal_fields = [], []
    for field_dict in record_dict.get("fields", []):
        for tag, val in field_dict.items():
            if isinstance(val, str):
                special_fields.append({"tag": tag, "value": val})
            elif isinstance(val, dict):
                marc_subfields = [
                    {"code": k, "value": v}
                    for sf in val.get("subfields", [])
                    for k, v in sf.items()
                ]
                normal_fields.append(
                    {
                        "tag": tag,
                        "ind1": val.get("ind1", ""),
                        "ind2": val.get("ind2", ""),
                        "subfields": marc_subfields,
                    }
                )
    rec["special_fields"] = special_fields
    rec["normal_fields"] = normal_fields
    rec["record_id"] = record_id
    rec["source"] = source
    if record_assessment_score:
        rec["quality_assessment"] = record_assessment_score
    existing_record = ExistingMarcRecord.model_validate(rec)
    return existing_record


def get_record_id_from_marc_dict(
    record_dict: dict[str, Any],
) -> Optional[str]:
    for field_dict in record_dict.get("fields", []):
        if "001" in field_dict:
            return field_dict["001"]
    return None


def parse_raw_record(
    record_data,
    encoding: str,
    source: str = "UNKNOWN",
    do_quality_assessment: bool = True,
    prefixes_to_skip: Optional[List[str]] = None,
) -> Optional[ExistingMarcRecord]:
    raw_data = record_data.encode(encoding)
    if encoding.lower() in ("utf-8", "utf8"):
        try:
            record = pymarc.Record(
                data=raw_data, to_unicode=True, force_utf8=True, hide_utf8_warnings=True
            )  # type: ignore
        except UnicodeDecodeError:
            # If UTF-8 decoding fails, skip this record
            logger.warning("Failed to decode record as UTF-8, skipping")
            return None
    else:
        record = pymarc.Record(data=raw_data)  # type: ignore

    try:
        record_dict = record.as_dict()
    except UnicodeDecodeError as e:
        # Some SUDOC records have encoding issues that can't be handled by pymarc
        # Skip these records rather than failing the entire search
        logger.warning(f"Failed to convert record to dict due to encoding issue: {e}")
        return None

    record_id = get_record_id_from_marc_dict(record_dict)

    if record_id is None:
        logger.warning("Record ID (001) not found in MARC record")
        return None

    if record_id and prefixes_to_skip:
        for prefix in prefixes_to_skip:
            if record_id.startswith(prefix):
                logger.info(f"Skipping record with ID {record_id} due to prefix filter")
                return None

    quality_assessment = None
    if do_quality_assessment:
        quality_assessment = rda_monograph_quality_dict(record_dict)
    if record_dict is not None:
        existing_marc_record = convert_marc_dict_to_existing_record_model(
            record_dict,
            record_id,
            source=source,
            record_assessment_score=quality_assessment.score
            if quality_assessment
            else None,
        )
        return existing_marc_record
    return None


def convert_marcxml_to_existing_record_model(
    marc_record_element: ET.Element,
    source: str = "UNKNOWN",
    do_quality_assessment: bool = True,
    namespaces: Optional[dict[str, str]] = None,
) -> Optional[ExistingMarcRecord]:
    """
    Convert a MARC XML record element to ExistingMarcRecord model.

    Args:
        marc_record_element: XML Element representing a MARC record
        source: Source catalogue name
        do_quality_assessment: Whether to perform quality assessment
        namespaces: XML namespaces dict (e.g., {"marc": "http://www.loc.gov/MARC21/slim"})

    Returns:
        ExistingMarcRecord or None if parsing fails
    """
    if namespaces is None:
        namespaces = {"marc": "http://www.loc.gov/MARC21/slim"}

    ns = namespaces

    # Extract leader
    leader_elem = marc_record_element.find("marc:leader", ns)
    leader = leader_elem.text if leader_elem is not None and leader_elem.text else ""

    # Extract control fields (001-009)
    special_fields = []
    record_id = ""

    for controlfield in marc_record_element.findall("marc:controlfield", ns):
        tag = controlfield.get("tag", "")
        value = controlfield.text if controlfield.text else ""
        special_fields.append({"tag": tag, "value": value})

        # Capture record ID from 001 field
        if tag == "001":
            record_id = value

    # Extract data fields (010+)
    normal_fields = []

    for datafield in marc_record_element.findall("marc:datafield", ns):
        tag = datafield.get("tag", "")
        ind1 = datafield.get("ind1", " ")
        ind2 = datafield.get("ind2", " ")

        # Extract subfields
        marc_subfields = []
        for subfield in datafield.findall("marc:subfield", ns):
            code = subfield.get("code", "")
            value = subfield.text if subfield.text else ""
            marc_subfields.append({"code": code, "value": value})

        normal_fields.append(
            {
                "tag": tag,
                "ind1": ind1,
                "ind2": ind2,
                "subfields": marc_subfields,
            }
        )

    # Build record dict for quality assessment
    record_dict = {"leader": leader, "fields": []}

    for sf in special_fields:
        record_dict["fields"].append({sf["tag"]: sf["value"]})

    for nf in normal_fields:
        subfields_list = [{sf["code"]: sf["value"]} for sf in nf["subfields"]]
        record_dict["fields"].append(
            {
                nf["tag"]: {
                    "ind1": nf["ind1"],
                    "ind2": nf["ind2"],
                    "subfields": subfields_list,
                }
            }
        )

    # Perform quality assessment if requested
    quality_assessment = None
    if do_quality_assessment:
        quality_assessment = rda_monograph_quality_dict(record_dict)

    # Build ExistingMarcRecord
    rec = {
        "leader": leader,
        "record_id": record_id,
        "source": source,
        "special_fields": special_fields,
        "normal_fields": normal_fields,
    }

    if quality_assessment:
        rec["quality_assessment"] = quality_assessment.score

    existing_record = ExistingMarcRecord.model_validate(rec)
    return existing_record
