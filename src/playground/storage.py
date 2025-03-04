from abc import ABC, abstractmethod
from typing import Optional
import logging
import boto3
from botocore.exceptions import ClientError
from config import config

logger = logging.getLogger(__name__)

class StorageClient(ABC):
    """Abstract base class for storage clients"""
    
    @abstractmethod
    async def upload_file(self, file_content: bytes, path: str, content_type: Optional[str] = None) -> bool:
        """Upload a file to storage"""
        pass
    
    @abstractmethod
    async def download_file(self, path: str) -> bytes:
        """Download a file from storage"""
        pass
    
    @abstractmethod
    async def delete_file(self, path: str) -> bool:
        """Delete a file from storage"""
        pass
    
    @abstractmethod
    async def get_file_url(self, path: str, expires_in: int = 3600) -> str:
        """Get a temporary URL for a file"""
        pass

class S3StorageClient(StorageClient):
    """S3 implementation of the storage client"""
    
    def __init__(self, bucket_name: str, region: str = "us-east-1"):
        """
        Initialize the S3 storage client
        
        Args:
            bucket_name: Name of the S3 bucket
            region: AWS region (default: us-east-1)
        """
        self.bucket_name = bucket_name
        
        # Create S3 client with credentials from config
        session_kwargs = {
            'aws_access_key_id': config.s3_access_key_id,
            'aws_secret_access_key': config.s3_secret_access_key,
            'region_name': region
        }
        
        # Add session token only if provided
        if config.s3_session_token:
            session_kwargs['aws_session_token'] = config.s3_session_token
        
        session = boto3.Session(**session_kwargs)
        self.s3_client = session.client('s3')
        
        # Verify credentials by attempting to list buckets
        try:
            self.s3_client.list_buckets()
        except ClientError as e:
            logger.error(f"Failed to initialize S3 client: {str(e)}")
            raise ValueError("Invalid AWS credentials or insufficient permissions")
    
    async def upload_file(self, file_content: bytes, path: str, content_type: Optional[str] = None) -> bool:
        """Upload a file to S3"""
        try:
            extra_args = {}
            if content_type:
                extra_args['ContentType'] = content_type
            
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=path,
                Body=file_content,
                **extra_args
            )
            return True
        except ClientError as e:
            logger.error(f"Error uploading file to S3: {str(e)}")
            raise
    
    async def download_file(self, path: str) -> bytes:
        """Download a file from S3"""
        try:
            response = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=path
            )
            return response['Body'].read()
        except ClientError as e:
            logger.error(f"Error downloading file from S3: {str(e)}")
            raise
    
    async def delete_file(self, path: str) -> bool:
        """Delete a file from S3"""
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=path
            )
            return True
        except ClientError as e:
            logger.error(f"Error deleting file from S3: {str(e)}")
            raise
    
    async def get_file_url(self, path: str, expires_in: int = 3600) -> str:
        """Get a temporary URL for an S3 file"""
        try:
            url = self.s3_client.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': self.bucket_name,
                    'Key': path
                },
                ExpiresIn=expires_in
            )
            return url
        except ClientError as e:
            logger.error(f"Error generating presigned URL: {str(e)}")
            raise 