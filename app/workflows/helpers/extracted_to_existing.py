from app.schemas.MARC.records import ExistingMARCRecord

def _normalize_indicator(value: object) -> str:
    if value is None:
        return ""
    return str(value)


def _normalize_subfields(subfields_raw: object) -> list[dict[str, str]]:
    if not isinstance(subfields_raw, list):
        return []

    subfields: list[dict[str, str]] = []
    for subfield in subfields_raw:
        if not isinstance(subfield, dict):
            continue
        subfields.append(
            {
                "code": str(subfield.get("code", "")),
                "value": str(subfield.get("value", "")),
            }
        )
    return subfields


def extracted_to_existing_marc(
    extracted_marc_record_json: dict[str, list[dict]],
    source: str = "Původní NEtransliterovaný záznam",
) -> ExistingMARCRecord:
    """
    Convert extracted MARC JSON to ExistingMARCRecord.

    The input is the output of render_MARC_json_candidates:
    - Control fields: {"008": [{"value": "..."}]}
    - Data fields: {"100": [{"candidates": [...], "selected_candidate_id": "..."}]}
    """
    control_fields: list[dict[str, str]] = []
    data_fields: list[dict[str, object]] = []

    for tag, tag_fields in extracted_marc_record_json.items():
        if not isinstance(tag_fields, list):
            continue

        for field in tag_fields:
            if not isinstance(field, dict):
                continue

            if "candidates" in field:
                candidates = field.get("candidates", [])
                if not isinstance(candidates, list) or len(candidates) == 0:
                    continue

                selected_candidate_id = field.get("selected_candidate_id")
                selected_candidate = None
                for candidate in candidates:
                    if (
                        isinstance(candidate, dict)
                        and candidate.get("id") == selected_candidate_id
                    ):
                        selected_candidate = candidate
                        break

                if selected_candidate is None and isinstance(candidates[0], dict):
                    selected_candidate = candidates[0]

                if selected_candidate is None:
                    continue

                marc_representation = selected_candidate.get("MARC_representation", {})
                if not isinstance(marc_representation, dict):
                    continue

                data_fields.append(
                    {
                        "tag": tag,
                        "ind1": _normalize_indicator(marc_representation.get("ind1")),
                        "ind2": _normalize_indicator(marc_representation.get("ind2")),
                        "subfields": _normalize_subfields(
                            marc_representation.get("subfields", [])
                        ),
                    }
                )
                continue

            if "subfields" in field or "ind1" in field or "ind2" in field:
                data_fields.append(
                    {
                        "tag": tag,
                        "ind1": _normalize_indicator(field.get("ind1")),
                        "ind2": _normalize_indicator(field.get("ind2")),
                        "subfields": _normalize_subfields(field.get("subfields", [])),
                    }
                )
                continue

            if "value" in field:
                control_fields.append({"tag": tag, "value": str(field.get("value", ""))})

    return ExistingMARCRecord.model_validate(
        {
            "record_id": "extracted_record1",
            "leader": "",
            "source": source,
            "control_fields": control_fields,
            "data_fields": data_fields,
        }
    )
