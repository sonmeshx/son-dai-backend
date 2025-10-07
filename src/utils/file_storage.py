"""
File Storage Service

Storage service for dashboard image uploads using S3-compatible storage.
"""

import io
import logging
import uuid
from typing import BinaryIO, Optional

import boto3
from botocore.exceptions import ClientError
from PIL import Image

from src.config import config

logger = logging.getLogger(__name__)


class FileValidationError(Exception):
    """Raised when file validation fails"""
    pass


class StorageService:
    """S3-compatible storage service for file uploads"""

    def __init__(self):
        self.bucket_name = config.storage_bucket_name
        self.base_url = config.storage_base_url
        self.max_file_size = config.max_file_size_mb * 1024 * 1024  # Convert to bytes
        self.allowed_types = config.allowed_image_types
        self._s3_client = None

    @property
    def s3_client(self):
        """Lazy initialization of S3 client to avoid empty credentials on module import"""
        if self._s3_client is None:
            # Validate credentials before initialization
            if not config.storage_access_key or not config.storage_secret_key:
                raise ValueError(
                    "Storage credentials not configured. Please set AWS_ACCESS_KEY_ID and "
                    "AWS_SECRET_ACCESS_KEY environment variables or mx_storage_access_key and "
                    "mx_storage_secret_key."
                )

            self._s3_client = boto3.client(
                's3',
                endpoint_url=config.storage_endpoint_url or None,
                aws_access_key_id=config.storage_access_key,
                aws_secret_access_key=config.storage_secret_key,
                region_name=config.storage_region
            )
            logger.info("S3 client initialized successfully")
        return self._s3_client

    def validate_image_file(self, file_content: bytes, filename: str, content_type: str) -> None:
        """Validate uploaded image file"""

        # Check file size
        if len(file_content) > self.max_file_size:
            raise FileValidationError(
                f"File size {len(file_content)} bytes exceeds maximum {self.max_file_size} bytes"
            )

        # Check content type
        if content_type not in self.allowed_types:
            raise FileValidationError(
                f"Content type {content_type} not allowed. Supported types: {self.allowed_types}"
            )

        # Validate image format by attempting to open with PIL
        try:
            image = Image.open(io.BytesIO(file_content))
            image.verify()
        except Exception as e:
            raise FileValidationError(f"Invalid image file: {str(e)}")

        logger.info(f"File validation passed for {filename} ({content_type}, {len(file_content)} bytes)")

    def generate_thumbnail(self, file_content: bytes, max_size: tuple = (200, 200)) -> bytes:
        """Generate thumbnail from image"""
        try:
            image = Image.open(io.BytesIO(file_content))

            # Convert RGBA to RGB if necessary
            if image.mode in ('RGBA', 'LA', 'P'):
                image = image.convert('RGB')

            # Create thumbnail maintaining aspect ratio
            image.thumbnail(max_size, Image.Resampling.LANCZOS)

            # Save thumbnail to bytes
            thumbnail_io = io.BytesIO()
            image.save(thumbnail_io, format='JPEG', quality=85, optimize=True)
            thumbnail_content = thumbnail_io.getvalue()

            logger.info(f"Generated thumbnail: {len(thumbnail_content)} bytes")
            return thumbnail_content

        except Exception as e:
            logger.error(f"Failed to generate thumbnail: {str(e)}")
            raise FileValidationError(f"Failed to generate thumbnail: {str(e)}")

    async def upload_file(
        self,
        file_content: bytes,
        filename: str,
        content_type: str,
        folder: str = "dashboard-images"
    ) -> tuple[str, str]:
        """
        Upload file to S3-compatible storage

        Returns:
            tuple: (image_url, thumbnail_url)
        """

        # Validate the file
        self.validate_image_file(file_content, filename, content_type)

        # Generate unique filename
        file_extension = filename.split('.')[-1].lower()
        unique_filename = f"{uuid.uuid4()}.{file_extension}"
        thumbnail_filename = f"{uuid.uuid4()}_thumb.jpg"

        # 1. Upload original image to storage
        image_key = f"{folder}/{unique_filename}"
        try:
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=image_key,
                Body=file_content,
                ContentType=content_type,
                ACL='public-read'
            )
            image_url = f"{self.base_url}/{self.bucket_name}/{image_key}"
            logger.info(f"Uploaded original image: {image_url}")
        except ClientError as e:
            logger.error(f"Failed to upload image: {str(e)}")
            raise FileValidationError(f"Failed to upload image: {str(e)}")

        # 2. Upload thumbnail to storage
        thumbnail_content = self.generate_thumbnail(file_content)
        thumbnail_key = f"{folder}/thumbnails/{thumbnail_filename}"
        try:
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=thumbnail_key,
                Body=thumbnail_content,
                ContentType='image/jpeg',
                ACL='public-read'
            )
            thumbnail_url = f"{self.base_url}/{self.bucket_name}/{thumbnail_key}"
            logger.info(f"Uploaded thumbnail: {thumbnail_url}")
        except ClientError as e:
            logger.error(f"Failed to upload thumbnail: {str(e)}")
            raise FileValidationError(f"Failed to upload thumbnail: {str(e)}")

        # 3. Return actual URLs
        return image_url, thumbnail_url

    async def delete_file(self, file_url: str) -> bool:
        """
        Delete file from S3-compatible storage

        Args:
            file_url: URL of the file to delete

        Returns:
            bool: True if deletion successful
        """

        # Extract key from URL
        if not file_url.startswith(self.base_url):
            logger.warning(f"File URL {file_url} does not match storage base URL")
            return False

        # Extract the key from URL: base_url/bucket/key -> key
        try:
            url_path = file_url.replace(f"{self.base_url}/{self.bucket_name}/", "")
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=url_path
            )
            logger.info(f"Deleted file: {file_url}")
            return True
        except ClientError as e:
            logger.error(f"Failed to delete file {file_url}: {str(e)}")
            return False


# Global storage service instance
storage_service = StorageService()