from datetime import datetime
import logging

from shared.db.schemas import TaskState
logger = logging.getLogger("auto-crop-ml")


def db_update_task_state(book_id: str, new_state: TaskState, db):
    """Update the state of a Hatchet task, store into BookRecord object."""
    result = db.book_records.update_one(
        {"_id": book_id},
        {"$set": {"state": new_state, "modified_at": datetime.now()}},
    )
    if result.matched_count == 0:
        raise Exception(f"BookRecord not found: {book_id}")

    logger.debug(f"Updated BookRecord {book_id} to state {new_state}")
    return {"status": "success", "updated_count": result.modified_count}