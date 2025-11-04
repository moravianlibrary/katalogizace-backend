from hatchet_sdk import Context
from shared.models.workflow.state import TaskState
from typing import Dict, List
from shared.workflows.services import Services
import json
import logging
from shared.models.workflow.provenance import Step
from shared.models.marc.fields import MarcField
from shared.models.workflow.context import WorkflowContext

logger = logging.getLogger(__name__)


def select_best_candidates(workflow_ctx: WorkflowContext):
    logger.info("Starting candidate selection for MARC fields")

    total_fields = 0
    fields_with_candidates = 0
    fields_selected = 0

    for marc_code, marc_code_fields in workflow_ctx.fields.items():
        logger.debug(
            f"Processing {len(marc_code_fields)} field(s) for MARC code {marc_code}"
        )

        for field in marc_code_fields:
            total_fields += 1

            if not field.candidates or len(field.candidates) == 0:
                logger.debug(
                    f"Field {marc_code} (id: {field.id}): No candidates available"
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
                    f"Field {marc_code} (id: {field.id}): Selected candidate {top_candidate.id} "
                    f"with score {field_max_score:.3f} from {len(field.candidates)} candidates"
                )
            else:
                logger.warning(
                    f"Field {marc_code} (id: {field.id}): No valid candidate found"
                )

    logger.info(
        f"Candidate selection complete: {fields_selected}/{fields_with_candidates} fields selected "
        f"({total_fields - fields_with_candidates} fields had no candidates)"
    )


def render_MARC_json_candidates(
    workflow_ctx: "WorkflowContext",
) -> Dict[str, List[Dict]]:
    fields = dict()

    for marc_code, marc_fields in workflow_ctx.fields.items():
        code_fields = []
        for field in marc_fields:
            candidate_reprs = []
            for candidate in field.candidates:
                marc_representation = candidate.marc_representation
                subfields = []
                for subfield in marc_representation.subfields:
                    subfields.append({"code": subfield.code, "value": subfield.value})

                candidate_reprs.append(
                    {
                        "id": candidate.id,
                        "score": candidate.score,
                        "marc_representation": {
                            "ind1": marc_representation.ind1,
                            "ind2": marc_representation.ind2,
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

        fields[marc_code] = code_fields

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
    marc_record = {}

    if workflow_ctx.field_008 is not None:
        logger.debug("Rendering 008 control field")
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
        logger.debug(f"Field 008: {field_008_value}")
    else:
        logger.warning("No 008 control field available")

    fields_rendered = 0
    fields_skipped = 0

    for marc_code, marc_fields in workflow_ctx.fields.items():
        rendered_fields = []

        for field in marc_fields:
            if field.selected_candidate_id is None:
                fields_skipped += 1
                logger.debug(
                    f"Field {marc_code} (id: {field.id}): No selected candidate, skipping"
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
                    f"Field {marc_code} (id: {field.id}): Selected candidate {field.selected_candidate_id} "
                    f"not found in candidates list"
                )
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
            fields_rendered += 1

            subfield_summary = ", ".join(
                [f"${sf['code']}" for sf in rendered_field["subfields"]]
            )
            logger.debug(
                f"Rendered field {marc_code} (ind1={marc_representation.ind1}, "
                f"ind2={marc_representation.ind2}): {subfield_summary}"
            )

        if rendered_fields:
            marc_record[marc_code] = rendered_fields

    logger.info(
        f"MARC JSON rendering complete: {fields_rendered} fields rendered, "
        f"{fields_skipped} fields skipped, {len(marc_record)} unique MARC codes"
    )
    return marc_record


def get_candidates_provenance_dict(fields: list[MarcField]) -> dict[str, list[Step]]:
    provenance_dict = {}

    ## how to make it JSON serializable so that I can save it in mongoDB?
    for field in fields:
        for candidate in field.candidates:
            key = candidate.id
            provenance_dict[key] = [step.model_dump() for step in candidate.provenance]
    return provenance_dict


def render_MARC_text(marc_json: Dict[str, List[Dict]]) -> str:
    """
    Converts MARC JSON format to MARC21 text format.

    Args:
        marc_json: Dictionary mapping MARC field codes to lists of field representations

    Returns:
        String in MARC21 text format
    """
    logger.info(
        f"Converting MARC JSON to text format ({len(marc_json)} unique field codes)"
    )
    lines = []

    sorted_tags = sorted(marc_json.keys(), key=lambda x: (len(x), x))
    logger.debug(f"Sorted MARC tags: {', '.join(sorted_tags)}")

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

    logger.info(f"MARC text rendering complete: {len(lines)} lines generated")
    return "\n".join(lines)


def upload_to_object_storage(
    services: Services,
    workflow_ctx: WorkflowContext,
    marc_text: str,
    marc_json: Dict[str, List[Dict]],
    marc_candidate_json: Dict[str, List[Dict]],
):
    """
    Uploads MARC text, MARC JSON, and workflow context dump to object storage.

    Args:
        services: Services instance for storage operations
        workflow_ctx: The workflow context containing book_id
        marc_text: The MARC21 text representation
        marc_json: The MARC JSON representation
    """
    logger.info("Uploading files to storage")
    try:
        services.storage.upload_text_file(
            "images", workflow_ctx.book_id, "record_marc.txt", data=marc_text
        )
        logger.debug(f"Uploaded record_marc.txt ({len(marc_text)} bytes)")
    except Exception as e:
        logger.error(f"Failed to upload record_marc.txt: {e}", exc_info=True)
        raise

    try:
        marc_json_str = json.dumps(marc_json, indent=2, ensure_ascii=False)
        services.storage.upload_text_file(
            "images",
            workflow_ctx.book_id,
            "record_marc_selected.json",
            data=marc_json_str,
        )
        logger.debug(f"Uploaded record_marc_selected.json ({len(marc_json_str)} bytes)")
    except Exception as e:
        logger.error(f"Failed to upload record_marc_selected.json: {e}", exc_info=True)
        raise

    try:
        workflow_dump = workflow_ctx.model_dump_json(indent=2)
        services.storage.upload_text_file(
            "images",
            workflow_ctx.book_id,
            "record_workflow_context_dump.json",
            data=workflow_dump,
        )
        logger.debug(
            f"Uploaded record_workflow_context_dump.json ({len(workflow_dump)} bytes)"
        )
    except Exception as e:
        logger.error(f"Failed to upload workflow context dump: {e}", exc_info=True)
        raise

    try:
        marc_candidate_json_str = json.dumps(
            marc_candidate_json, indent=2, ensure_ascii=False
        )
        services.storage.upload_text_file(
            "images",
            workflow_ctx.book_id,
            "record_marc_candidates.json",
            data=marc_candidate_json_str,
        )
        logger.debug(
            f"Uploaded record_marc_candidates.json ({len(marc_candidate_json_str)} bytes)"
        )
    except Exception as e:
        logger.error(
            f"Failed to upload record_marc_candidates.json: {e}", exc_info=True
        )
        raise
    logger.info("All files uploaded successfully to storage")


def render_MARC_text_from_workflow(workflow_ctx: "WorkflowContext") -> str:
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
    async def postprocessing(input, ctx: Context) -> WorkflowContext:
        logger.info(f"Starting postprocessing task for book: {input.book_id}")

        if parents and len(parents) > 0:
            logger.debug(f"Retrieved output from parent task: {parents[0]}")
            parent_task_output = ctx.task_output(parents[0])
        else:
            logger.debug("No parent task, using input directly")
            parent_task_output = input

        try:
            workflow_ctx: WorkflowContext = WorkflowContext.model_validate(
                parent_task_output
            )
            logger.debug("Successfully validated workflow context")
        except Exception as e:
            logger.error(f"Failed to validate workflow context: {e}", exc_info=True)
            raise

        select_best_candidates(workflow_ctx)

        marc_candidate_json = render_MARC_json_candidates(workflow_ctx)
        marc_record = render_MARC_json(workflow_ctx)
        marc_text = render_MARC_text(marc_record)
        try:
            upload_to_object_storage(
                services, workflow_ctx, marc_text, marc_record, marc_candidate_json
            )
        except Exception as e:
            logger.error(f"Failed to upload files to storage: {e}", exc_info=True)
            raise

        logger.info("All files uploaded successfully to storage")

        # Save MARC record to database and mark as completed
        logger.info(f"Updating database record for book: {workflow_ctx.book_id}")
        try:
            await services.db_service.update_book_result(
                workflow_ctx.book_id, marc_candidate_json, TaskState.COMPLETED
            )
            logger.info(
                f"Database updated successfully for book: {workflow_ctx.book_id}"
            )
        except Exception as e:
            logger.error(
                f"Failed to update database with MARC record for book {workflow_ctx.book_id}: {e}",
                exc_info=True,
            )

        try:
            provenance_dict = get_candidates_provenance_dict(
                [field for fields in workflow_ctx.fields.values() for field in fields]
            )

            logger.info(
                f"Provenance information updated successfully for book: {workflow_ctx.book_id}"
            )
            await services.db_service.update_book_provenance(
                workflow_ctx.book_id, provenance_dict
            )
        except Exception as e:
            logger.error(
                f"Failed to update database with provenance for book {workflow_ctx.book_id}: {e}",
                exc_info=True,
            )

        logger.info(
            f"Successfully completed postprocessing task for book: {input.book_id}"
        )
        return workflow_ctx

    return postprocessing
