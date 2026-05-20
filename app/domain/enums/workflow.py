from enum import Enum


class ProcessState(str, Enum):
    CREATED = "created"
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    READY = "ready"
    FAILED = "failed"
    COMPLETED = "completed"


class RecordState(str, Enum):
    NEW = "new"
    EDITED = "edited"
    REVIEWED = "reviewed"
    COMPLETED = "completed"
