from enum import Enum

class SortOrder(str, Enum):
    ASC = "asc"
    DESC = "desc"

class TimestampSortField(str, Enum):
    MODIFIED_AT = "modified_at"
    CREATED_AT = "created_at"
