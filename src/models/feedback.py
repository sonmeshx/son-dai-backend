import sys
sys.dont_write_bytecode = True

from odmantic import Model, Field
from datetime import datetime, timezone
from typing import Optional
from pydantic import HttpUrl, field_serializer
import uuid

class Feedback(Model):
    """Model for storing user feedback."""
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_field=True)
    page_url: HttpUrl
    rating: bool  # True for thumbs up, False for thumbs down
    comments: Optional[str] = None
    screenshot_filename: Optional[str] = None # Store filename/path if saved separately
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    user_identifier: Optional[str] = None # Optional user identifier if available

    @field_serializer('page_url')
    def serialize_url(self, url: HttpUrl):
        return str(url)

    model_config = {
        "collection": "feedback" # Explicitly set collection name
    } 