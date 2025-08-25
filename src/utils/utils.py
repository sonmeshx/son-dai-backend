from datetime import datetime


def serialize_datetime(value: datetime) -> str:
    """Serialize datetime to RFC 3339 format"""
    if value is None:
        return None
    # RFC 3339 format: YYYY-MM-DDTHH:%M:%S.sssZ
    return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-3] + "Z"
