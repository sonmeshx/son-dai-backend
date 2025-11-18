"""
Unit tests for file storage service
"""

import io
import pytest
from PIL import Image

from src.utils.file_storage import StorageService, FileValidationError


class TestStorageService:
    """Test storage service functionality"""

    def setup_method(self):
        self.storage = StorageService()

    def create_test_image(self, format="JPEG", size=(100, 100)) -> bytes:
        """Create a test image for testing"""
        image = Image.new("RGB", size, color="red")
        img_bytes = io.BytesIO()
        image.save(img_bytes, format=format)
        return img_bytes.getvalue()

    def test_validate_image_file_success(self):
        """Test successful image validation"""
        image_content = self.create_test_image()

        # Should not raise exception
        self.storage.validate_image_file(
            image_content, "test.jpg", "image/jpeg"
        )

    def test_validate_image_file_invalid_type(self):
        """Test validation fails for invalid content type"""
        image_content = self.create_test_image()

        with pytest.raises(FileValidationError, match="Content type.*not allowed"):
            self.storage.validate_image_file(
                image_content, "test.txt", "text/plain"
            )

    def test_validate_image_file_too_large(self):
        """Test validation fails for oversized file"""
        # Create large content (larger than max size)
        large_content = b"x" * (self.storage.max_file_size + 1)

        with pytest.raises(FileValidationError, match="File size.*exceeds maximum"):
            self.storage.validate_image_file(
                large_content, "test.jpg", "image/jpeg"
            )

    def test_validate_image_file_corrupted(self):
        """Test validation fails for corrupted image"""
        corrupted_content = b"not an image"

        with pytest.raises(FileValidationError, match="Invalid image file"):
            self.storage.validate_image_file(
                corrupted_content, "test.jpg", "image/jpeg"
            )

    def test_generate_thumbnail(self):
        """Test thumbnail generation"""
        image_content = self.create_test_image(size=(500, 300))

        thumbnail_content = self.storage.generate_thumbnail(image_content)

        # Verify thumbnail is smaller than original
        assert len(thumbnail_content) < len(image_content)

        # Verify thumbnail is valid image
        thumbnail_image = Image.open(io.BytesIO(thumbnail_content))
        assert thumbnail_image.size[0] <= 200  # Max width
        assert thumbnail_image.size[1] <= 200  # Max height

    def test_generate_thumbnail_rgba_conversion(self):
        """Test thumbnail generation with RGBA image"""
        # Create RGBA image
        image = Image.new("RGBA", (100, 100), color=(255, 0, 0, 128))
        img_bytes = io.BytesIO()
        image.save(img_bytes, format="PNG")
        rgba_content = img_bytes.getvalue()

        thumbnail_content = self.storage.generate_thumbnail(rgba_content)

        # Should successfully generate thumbnail
        thumbnail_image = Image.open(io.BytesIO(thumbnail_content))
        assert thumbnail_image.mode == "RGB"  # Should be converted to RGB

    @pytest.mark.asyncio
    async def test_upload_file_success(self):
        """Test successful file upload simulation"""
        image_content = self.create_test_image()

        image_url, thumbnail_url = await self.storage.upload_file(
            image_content, "test.jpg", "image/jpeg"
        )

        # Verify URLs are generated
        assert image_url.startswith(self.storage.base_url)
        assert thumbnail_url.startswith(self.storage.base_url)
        assert "dashboard-images" in image_url
        assert "thumbnails" in thumbnail_url

    @pytest.mark.asyncio
    async def test_upload_file_validation_failure(self):
        """Test upload fails with invalid file"""
        invalid_content = b"not an image"

        with pytest.raises(FileValidationError):
            await self.storage.upload_file(
                invalid_content, "test.jpg", "image/jpeg"
            )

    @pytest.mark.asyncio
    async def test_delete_file_success(self):
        """Test file deletion simulation"""
        file_url = f"{self.storage.base_url}/{self.storage.bucket_name}/test/image.jpg"

        result = await self.storage.delete_file(file_url)

        assert result is True

    @pytest.mark.asyncio
    async def test_delete_file_wrong_base_url(self):
        """Test deletion fails for wrong base URL"""
        file_url = "https://other-storage.com/bucket/image.jpg"

        result = await self.storage.delete_file(file_url)

        assert result is False