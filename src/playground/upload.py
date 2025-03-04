import pandas as pd
from typing import List, Dict, Any
import logging
from datetime import datetime
from models.upload import CSVUpload, UploadStatus
from models.data import SchemaField, DataType
from async_mongo_client import engine

logger = logging.getLogger(__name__)

class UploadService:
    def __init__(self, storage_client):
        """
        Initialize the upload service
        
        Args:
            storage_client: Storage client instance (e.g., S3, GCS)
        """
        self.storage_client = storage_client
    
    async def process_csv_upload(
        self,
        file_content: bytes,
        filename: str,
        organization_id: str,
        user_id: str
    ) -> CSVUpload:
        """
        Process a CSV file upload
        
        Args:
            file_content: Raw bytes of the CSV file
            filename: Original filename
            organization_id: ID of the organization
            user_id: ID of the user who uploaded the file
            
        Returns:
            CSVUpload object with metadata
        """
        try:
            # Read CSV into pandas DataFrame
            df = pd.read_csv(pd.io.common.BytesIO(file_content))
            
            # Generate schema from DataFrame
            schema = []
            for col in df.columns:
                # Determine data type
                dtype = df[col].dtype
                if pd.api.types.is_numeric_dtype(dtype):
                    data_type = DataType.number
                elif pd.api.types.is_datetime64_any_dtype(dtype):
                    data_type = DataType.date
                elif pd.api.types.is_bool_dtype(dtype):
                    data_type = DataType.boolean
                else:
                    data_type = DataType.string
                
                # Create schema field
                field = SchemaField(
                    name=col,
                    data_type=data_type,
                    primary=False,  # We don't know primary keys from CSV
                    optional=df[col].isna().any(),
                    meta=f"CSV column from {filename}",
                    description=f"Column from CSV upload {filename}"
                )
                schema.append(field)
            
            # Generate storage path
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            storage_path = f"organizations/{organization_id}/uploads/{timestamp}_{filename}"
            
            # Upload to storage
            await self.storage_client.upload_file(
                file_content,
                storage_path,
                content_type="text/csv"
            )
            
            # Create upload record
            upload = CSVUpload(
                organization_id=organization_id,
                user_id=user_id,
                original_filename=filename,
                bucket_path=storage_path,
                file_size_bytes=len(file_content),
                row_count=len(df),
                column_count=len(df.columns),
                schema=schema,
                status=UploadStatus.COMPLETED,
                processed_at=datetime.utcnow()
            )
            
            # Save to MongoDB using ODMantic
            await engine.save(upload)
            
            return upload
            
        except Exception as e:
            logger.error(f"Error processing CSV upload: {str(e)}")
            # Create failed upload record
            failed_upload = CSVUpload(
                organization_id=organization_id,
                user_id=user_id,
                original_filename=filename,
                bucket_path="",
                file_size_bytes=len(file_content),
                row_count=0,
                column_count=0,
                schema=[],
                status=UploadStatus.FAILED,
                error_message=str(e)
            )
            await engine.save(failed_upload)
            raise
    
    async def get_organization_uploads(
        self,
        organization_id: str,
        skip: int = 0,
        limit: int = 10
    ) -> List[CSVUpload]:
        """
        Get uploads for an organization
        
        Args:
            organization_id: ID of the organization
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of CSVUpload objects
        """
        return await engine.find(
            CSVUpload,
            CSVUpload.organization_id == organization_id,
            skip=skip,
            limit=limit,
            sort=CSVUpload.created_at.desc()
        )
    
    async def get_upload(self, upload_id: str) -> CSVUpload:
        """
        Get a specific upload by ID
        
        Args:
            upload_id: ID of the upload
            
        Returns:
            CSVUpload object
        """
        upload = await engine.find_one(CSVUpload, CSVUpload.id == upload_id)
        if not upload:
            raise ValueError(f"Upload not found: {upload_id}")
        return upload
    
    async def delete_upload(self, upload_id: str) -> bool:
        """
        Delete an upload and its associated file
        
        Args:
            upload_id: ID of the upload to delete
            
        Returns:
            True if successful, False otherwise
        """
        upload = await self.get_upload(upload_id)
        
        # Delete from storage
        if upload.bucket_path:
            await self.storage_client.delete_file(upload.bucket_path)
        
        # Delete from MongoDB
        await engine.delete(upload)
        return True 