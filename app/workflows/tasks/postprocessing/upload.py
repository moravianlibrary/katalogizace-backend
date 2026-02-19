from typing import Dict, List
import json
import logging
from app.workflows.workflow_services import WorkflowServices
from app.schemas.workflow.context import WorkflowContext
from app.core.settings import get_common_settings

logger = logging.getLogger(__name__)
common_settings = get_common_settings()


def upload_to_object_storage(
    services: WorkflowServices,
    workflow_ctx: WorkflowContext,
    MARC_text: str,
    MARC_json: Dict[str, List[Dict]],
    MARC_candidate_json: Dict[str, List[Dict]],
):
    """
    Uploads MARC text, MARC JSON, and workflow context dump to object storage.

    Args:
        services: WorkflowServices instance for storage operations
        workflow_ctx: The workflow context containing book_id
        MARC_text: The MARC21 text representation
        MARC_json: The MARC JSON representation
    """
    logger.info("Uploading files to storage")
    try:
        services.storage.upload_text_file(
            common_settings.minio_bucket_name,
            workflow_ctx.book_id,
            "record_MARC.txt",
            data=MARC_text,
        )
        logger.debug(f"Uploaded record_MARC.txt ({len(MARC_text)} bytes)")
    except Exception as e:
        logger.error(f"Failed to upload record_MARC.txt: {e}", exc_info=True)
        raise

    try:
        MARC_json_str = json.dumps(MARC_json, indent=2, ensure_ascii=False)
        services.storage.upload_text_file(
            common_settings.minio_bucket_name,
            workflow_ctx.book_id,
            "record_MARC_selected.json",
            data=MARC_json_str,
        )
        logger.debug(f"Uploaded record_MARC_selected.json ({len(MARC_json_str)} bytes)")
    except Exception as e:
        logger.error(f"Failed to upload record_MARC_selected.json: {e}", exc_info=True)
        raise

    try:
        workflow_dump = workflow_ctx.model_dump_json(indent=2)
        services.storage.upload_text_file(
            common_settings.minio_bucket_name,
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
        MARC_candidate_json_str = json.dumps(
            MARC_candidate_json, indent=2, ensure_ascii=False
        )
        services.storage.upload_text_file(
            common_settings.minio_bucket_name,
            workflow_ctx.book_id,
            "record_MARC_candidates.json",
            data=MARC_candidate_json_str,
        )
        logger.debug(
            f"Uploaded record_MARC_candidates.json ({len(MARC_candidate_json_str)} bytes)"
        )
    except Exception as e:
        logger.error(
            f"Failed to upload record_MARC_candidates.json: {e}", exc_info=True
        )
        raise
    logger.info("All files uploaded successfully to storage")
