from enum import Enum


class TaskState(str, Enum):
    NEW = "new"
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    READY = "ready"
    FAILED = "failed"
    COMPLETED = "completed"
