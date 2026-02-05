from datetime import datetime, UTC


def utc_now() -> datetime:
    """Return current UTC datetime (timezone-naive for database compatibility).

    Uses datetime.now(UTC) to avoid deprecated utcnow(), then strips timezone
    for compatibility with TIMESTAMP WITHOUT TIME ZONE columns.
    """
    return datetime.now(UTC).replace(tzinfo=None)


def serialize_datetime(value) -> str:
    """Serialize datetime to RFC 3339 format"""
    if value is None:
        return None

    # If value is already a string, return as is (it's likely already formatted)
    if isinstance(value, str):
        return value

    # If it's a datetime object, format it
    if isinstance(value, datetime):
        # RFC 3339 format: YYYY-MM-DDTHH:%M:%S.sssZ
        return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-3] + "Z"

    # Fallback: convert to string
    return str(value)
