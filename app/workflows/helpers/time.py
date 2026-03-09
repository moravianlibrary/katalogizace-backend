from datetime import datetime
from zoneinfo import ZoneInfo


def get_current_time(timezone_str: str = "Europe/Prague") -> datetime:
    return datetime.now(tz=ZoneInfo(timezone_str))
