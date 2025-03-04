from datetime import datetime
from typing import List, Dict, Any, Optional
from odmantic import Model
from models.data import SchemaField
from enum import Enum

class UploadStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class CSVUpload(Model):
    """Model for CSV upload metadata"""
    organization_id: str
    user_id: str
    original_filename: str
    bucket_path: str
    file_size_bytes: int
    row_count: int
    column_count: int
    schema: List[SchemaField]
    status: UploadStatus = UploadStatus.PENDING
    error_message: Optional[str] = None
    created_at: datetime = datetime.utcnow()
    updated_at: datetime = datetime.utcnow()
    processed_at: Optional[datetime] = None

    class Meta:
        collection = "uploads" 