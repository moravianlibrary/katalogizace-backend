from typing import Dict, List
import logging
from app.schemas.workflow.provenance import Step
from app.schemas.MARC.fields import MARCDataField, MARCControlField
from app.schemas.workflow.context import WorkflowContext

logger = logging.getLogger(__name__)

def select_best_candidates(data_fields: Dict[str, list[MARCDataField]] ):
    logger.info("Starting candidate selection for MARC fields")

    total_fields = 0
    fields_with_candidates = 0
    fields_selected = 0

    for MARC_code, MARC_code_fields in data_fields.items():
        logger.debug(
            f"Processing {len(MARC_code_fields)} field(s) for MARC code {MARC_code}"
        )

        for field in MARC_code_fields:
            total_fields += 1

            if not field.candidates or len(field.candidates) == 0:
                logger.debug(
                    f"Field {MARC_code} (id: {field.id}): No candidates available"
                )
                continue

            fields_with_candidates += 1
            field_max_score = 0
            top_candidate = None

            for candidate in field.candidates:
                if candidate.score > field_max_score:
                    field_max_score = candidate.score
                    top_candidate = candidate

            if top_candidate is not None:
                field.selected_candidate_id = top_candidate.id
                fields_selected += 1
                logger.debug(
                    f"Field {MARC_code} (id: {field.id}): Selected candidate {top_candidate.id} "
                    f"with score {field_max_score:.3f} from {len(field.candidates)} candidates"
                )
            else:
                logger.warning(
                    f"Field {MARC_code} (id: {field.id}): No valid candidate found"
                )

    logger.info(
        f"Candidate selection complete: {fields_selected}/{fields_with_candidates} fields selected "
        f"({total_fields - fields_with_candidates} fields had no candidates)"
    )


def render_MARC_json_candidates(
    control_fields: Dict[str, list[MARCControlField]], data_fields: Dict[str, list[MARCDataField]] 
) -> Dict[str, List[Dict]]:
    fields = dict()

    # 1. render control fields
    for MARC_code, MARC_control_fields in control_fields.items():
        code_fields = []
        for field in MARC_control_fields:
            code_fields.append(
                {
                    # "id": field.id,
                    "value": field.value,
                }
            )

        fields[MARC_code] = code_fields

    # 2. render normal fields with candidates
    for MARC_code, MARC_fields in data_fields.items():
        code_fields = []
        for field in MARC_fields:
            candidate_reprs = []
            for candidate in field.candidates:
                MARC_representation = candidate.MARC_representation
                subfields = []
                for subfield in MARC_representation.subfields:
                    subfields.append({"code": subfield.code, "value": subfield.value})

                candidate_reprs.append(
                    {
                        "id": candidate.id,
                        "score": candidate.score,
                        "MARC_representation": {
                            "ind1": MARC_representation.ind1,
                            "ind2": MARC_representation.ind2,
                            "subfields": subfields,
                        },
                    }
                )

            code_fields.append(
                {
                    "id": field.id,
                    "candidates": candidate_reprs,
                    "selected_candidate_id": field.selected_candidate_id,
                }
            )

        fields[MARC_code] = code_fields

    return fields


def render_MARC_json(workflow_ctx: "WorkflowContext") -> Dict[str, List[Dict]]:
    """
    Returns:
        Dict mapping MARC field codes to lists of field representations.
        Each field representation contains:
        - tag: MARC field code (e.g., "100", "245", "008")
        - ind1: First indicator (or None)
        - ind2: Second indicator (or None)
        - subfields: List of subfield dicts with 'code' and 'value'
        - value: For control fields like 008 (direct string value)
    """
    logger.info("Starting MARC JSON rendering")
    MARC_record = {}

    if workflow_ctx.field_008 is not None:
        logger.debug("Rendering 008 control field")
        field_008_value = workflow_ctx.field_008.build_008_string()
        MARC_record["008"] = [
            {
                "tag": "008",
                "ind1": None,
                "ind2": None,
                "subfields": [],
                "value": field_008_value,
            }
        ]
        logger.debug(f"Field 008: {field_008_value}")
    else:
        logger.warning("No 008 control field available")

    fields_rendered = 0
    fields_skipped = 0

    for MARC_code, MARC_fields in workflow_ctx.data_fields.items():
        rendered_fields = []

        for field in MARC_fields:
            if field.selected_candidate_id is None:
                fields_skipped += 1
                logger.debug(
                    f"Field {MARC_code} (id: {field.id}): No selected candidate, skipping"
                )
                continue

            selected_candidate = None
            for candidate in field.candidates:
                if candidate.id == field.selected_candidate_id:
                    selected_candidate = candidate
                    break

            if selected_candidate is None:
                fields_skipped += 1
                logger.warning(
                    f"Field {MARC_code} (id: {field.id}): Selected candidate {field.selected_candidate_id} "
                    f"not found in candidates list"
                )
                continue

            MARC_representation = selected_candidate.MARC_representation

            rendered_field = {
                "tag": MARC_code,
                "ind1": MARC_representation.ind1,
                "ind2": MARC_representation.ind2,
                "subfields": [],
            }

            for subfield in MARC_representation.subfields:
                rendered_field["subfields"].append(
                    {"code": subfield.code, "value": subfield.value}
                )

            rendered_fields.append(rendered_field)
            fields_rendered += 1

            subfield_summary = ", ".join(
                [f"${sf['code']}" for sf in rendered_field["subfields"]]
            )
            logger.debug(
                f"Rendered field {MARC_code} (ind1={MARC_representation.ind1}, "
                f"ind2={MARC_representation.ind2}): {subfield_summary}"
            )

        if rendered_fields:
            MARC_record[MARC_code] = rendered_fields

    logger.info(
        f"MARC JSON rendering complete: {fields_rendered} fields rendered, "
        f"{fields_skipped} fields skipped, {len(MARC_record)} unique MARC codes"
    )
    return MARC_record


def get_candidates_provenance_dict(
    fields: list[MARCDataField],
) -> dict[str, list[Step]]:
    provenance_dict = {}

    for field in fields:
        for candidate in field.candidates:
            key = candidate.id
            provenance_dict[key] = [step.model_dump() for step in candidate.provenance]
    return provenance_dict


def render_MARC_text(MARC_json: Dict[str, List[Dict]]) -> str:
    """
    Converts MARC JSON format to MARC21 text format.

    Args:
        MARC_json: Dictionary mapping MARC field codes to lists of field representations

    Returns:
        String in MARC21 text format
    """
    logger.info(
        f"Converting MARC JSON to text format ({len(MARC_json)} unique field codes)"
    )
    lines = []

    sorted_tags = sorted(MARC_json.keys(), key=lambda x: (len(x), x))
    logger.debug(f"Sorted MARC tags: {', '.join(sorted_tags)}")

    for tag in sorted_tags:
        fields = MARC_json[tag]

        for field in fields:
            tag_code = field["tag"]
            ind1 = field.get("ind1", " ")
            ind2 = field.get("ind2", " ")
            subfields = field.get("subfields", [])
            value = field.get("value")  # For control fields

            if ind1 is None or ind1 == "":
                ind1 = " "
            elif len(str(ind1)) > 1:
                ind1 = str(ind1)[0]
            else:
                ind1 = str(ind1)

            if ind2 is None or ind2 == "":
                ind2 = " "
            elif len(str(ind2)) > 1:
                ind2 = str(ind2)[0]
            else:
                ind2 = str(ind2)

            if tag_code.startswith("00") and len(tag_code) == 3:
                if value is not None:
                    # Control field with direct value (like 008)
                    lines.append(f"     {tag_code}                 {value}")
                elif subfields and len(subfields) > 0:
                    field_value = subfields[0]["value"]
                    lines.append(f"     {tag_code}                 {field_value}")
            else:
                # Regular data fields with indicators and subfields
                subfield_str = ""
                for subfield in subfields:
                    code = subfield["code"]
                    subfield_value = subfield["value"]
                    subfield_str += f" |{code} {subfield_value}"

                lines.append(
                    f"     {tag_code}                {ind1}{ind2}{subfield_str}"
                )

    logger.info(f"MARC text rendering complete: {len(lines)} lines generated")
    return "\n".join(lines)
