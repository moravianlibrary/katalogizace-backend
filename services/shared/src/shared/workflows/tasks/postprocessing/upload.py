from typing import Dict, List
from shared.workflows.services import Services
import json
import logging
from shared.models.workflow.context import WorkflowContext

logger = logging.getLogger(__name__)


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
