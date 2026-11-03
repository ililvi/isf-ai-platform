from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def get_world_time(timezone_name):
    try:
        now = datetime.now(ZoneInfo(timezone_name))
        return {
            "timezone": timezone_name,
            "datetime": now.isoformat(timespec="seconds"),
        }
    except ZoneInfoNotFoundError:
        return {"error": "지원하지 않는 시간대입니다."}