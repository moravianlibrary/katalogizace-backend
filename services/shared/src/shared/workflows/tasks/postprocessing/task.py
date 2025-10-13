from hatchet_sdk import Context
from shared.models.pipelineModels import WorkflowContext
from typing import Dict, List
from shared.workflows.services import Services
import json


def select_best_candidates(workflow_ctx: WorkflowContext):
    for marc_code, marc_code_fields in workflow_ctx.fields.items():
        for field in marc_code_fields:
            field_max_score = 0
            top_candidate = None
            for candidate in field.candidates:
                if candidate.score > field_max_score:
                    field_max_score = candidate.score
                    top_candidate = candidate
            if top_candidate is not None:
                field.selected_candidate_id = top_candidate.id


def render_MARC_json(workflow_ctx: WorkflowContext) -> Dict[str, List[Dict]]:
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
    marc_record = {}

    if workflow_ctx.field_008 is not None:
        field_008_value = workflow_ctx.field_008.build_008_string()
        marc_record["008"] = [
            {
                "tag": "008",
                "ind1": None,
                "ind2": None,
                "subfields": [],
                "value": field_008_value,
            }
        ]

    for marc_code, marc_fields in workflow_ctx.fields.items():
        rendered_fields = []

        for field in marc_fields:
            if field.selected_candidate_id is None:
                continue

            selected_candidate = None
            for candidate in field.candidates:
                if candidate.id == field.selected_candidate_id:
                    selected_candidate = candidate
                    break

            if selected_candidate is None:
                continue

            marc_representation = selected_candidate.marc_representation

            rendered_field = {
                "tag": marc_code,
                "ind1": marc_representation.ind1,
                "ind2": marc_representation.ind2,
                "subfields": [],
            }

            for subfield in marc_representation.subfields:
                rendered_field["subfields"].append(
                    {"code": subfield.code, "value": subfield.value}
                )

            rendered_fields.append(rendered_field)

        if rendered_fields:
            marc_record[marc_code] = rendered_fields

    return marc_record


def render_MARC_text(marc_json: Dict[str, List[Dict]]) -> str:
    """
    Converts MARC JSON format to MARC21 text format.

    Args:
        marc_json: Dictionary mapping MARC field codes to lists of field representations

    Returns:
        String in MARC21 text format
    """
    lines = []

    sorted_tags = sorted(marc_json.keys(), key=lambda x: (len(x), x))

    for tag in sorted_tags:
        fields = marc_json[tag]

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

    return "\n".join(lines)


def render_MARC_text_from_workflow(workflow_ctx: WorkflowContext) -> str:
    """
    Convenience function to render MARC text directly from WorkflowContext.

    Args:
        workflow_ctx: The workflow context containing fields and candidates

    Returns:
        String in MARC21 text format
    """
    marc_json = render_MARC_json(workflow_ctx)
    return render_MARC_text(marc_json)


def register(workflow, services: Services, parents=None):
    @workflow.task(parents=parents)
    def postprocessing(input, ctx: Context) -> WorkflowContext:
        if parents and len(parents) > 0:
            parent_task_output = ctx.task_output(parents[0])
        else:
            parent_task_output = input

        workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
            parent_task_output
        )

        select_best_candidates(workflow_ctx)

        marc_record = render_MARC_json(workflow_ctx)
        marc_text = render_MARC_text(marc_record)

        # Upload files to MinIO
        services.storage.upload_text_file(
            "images", workflow_ctx.book_id, "record_marc.txt", data=marc_text
        )
        services.storage.upload_text_file(
            "images",
            workflow_ctx.book_id,
            "record_marc_selected.json",
            data=json.dumps(marc_record, indent=2, ensure_ascii=False),
        )
        services.storage.upload_text_file(
            "images",
            workflow_ctx.book_id,
            "record_workflow_context_dump.json",
            data=workflow_ctx.model_dump_json(indent=2),
        )

        # Save MARC record to database and mark as completed
        try:
            from shared.models.schemas import TaskState
            from datetime import datetime

            services.db.book_records.update_one(
                {"_id": workflow_ctx.book_id},
                {
                    "$set": {
                        "marc_record": marc_record,
                        "state": TaskState.completed.value,
                        "modified_at": datetime.now(),
                    }
                },
            )
        except Exception as e:
            print(f"Failed to update database with MARC record: {e}")

        return workflow_ctx

    return postprocessing
