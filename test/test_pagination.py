"""
Tests for the pagination models to ensure they work correctly.
"""

import pytest

from models.sql_models import PaginatedResponse, PaginationInfo


class TestPaginationInfo:
    """Test the PaginationInfo model."""

    def test_create_basic_pagination(self):
        """Test creating basic pagination info."""
        pagination = PaginationInfo.create(page=1, page_size=10, total_count=25)

        assert pagination.page == 1
        assert pagination.page_size == 10
        assert pagination.total_count == 25
        assert pagination.total_pages == 3
        assert pagination.has_next is True
        assert pagination.has_previous is False
        assert pagination.next_page == 2
        assert pagination.previous_page is None
        assert pagination.start_index == 0
        assert pagination.end_index == 10

    def test_create_last_page_pagination(self):
        """Test creating pagination info for the last page."""
        pagination = PaginationInfo.create(page=3, page_size=10, total_count=25)

        assert pagination.page == 3
        assert pagination.page_size == 10
        assert pagination.total_count == 25
        assert pagination.total_pages == 3
        assert pagination.has_next is False
        assert pagination.has_previous is True
        assert pagination.next_page is None
        assert pagination.previous_page == 2
        assert pagination.start_index == 20
        assert pagination.end_index == 25

    def test_create_single_page_pagination(self):
        """Test creating pagination info for a single page."""
        pagination = PaginationInfo.create(page=1, page_size=10, total_count=5)

        assert pagination.page == 1
        assert pagination.page_size == 10
        assert pagination.total_count == 5
        assert pagination.total_pages == 1
        assert pagination.has_next is False
        assert pagination.has_previous is False
        assert pagination.next_page is None
        assert pagination.previous_page is None
        assert pagination.start_index == 0
        assert pagination.end_index == 5

    def test_create_empty_pagination(self):
        """Test creating pagination info for empty results."""
        pagination = PaginationInfo.create(page=1, page_size=10, total_count=0)

        assert pagination.page == 1
        assert pagination.page_size == 10
        assert pagination.total_count == 0
        assert pagination.total_pages == 0
        assert pagination.has_next is False
        assert pagination.has_previous is False
        assert pagination.next_page is None
        assert pagination.previous_page is None
        assert pagination.start_index == 0
        assert pagination.end_index == 0

    def test_computed_fields(self):
        """Test that computed fields are calculated correctly."""
        pagination = PaginationInfo.create(page=2, page_size=15, total_count=50)

        # Test start_index
        expected_start = (2 - 1) * 15
        assert pagination.start_index == expected_start

        # Test end_index
        expected_end = min(expected_start + 15, 50)
        assert pagination.end_index == expected_end


class TestPaginatedResponse:
    """Test the PaginatedResponse model."""

    def test_create_basic_response(self):
        """Test creating a basic paginated response."""
        data = ["item1", "item2", "item3"]
        response = PaginatedResponse.create(
            data=data, page=1, page_size=10, total_count=25
        )

        assert response.data == data
        assert response.pagination.page == 1
        assert response.pagination.page_size == 10
        assert response.pagination.total_count == 25
        assert response.meta == {}

    def test_create_response_with_meta(self):
        """Test creating a paginated response with metadata."""
        data = ["item1", "item2"]
        meta = {"filter": "active", "sort": "name"}

        response = PaginatedResponse.create(
            data=data, page=2, page_size=5, total_count=10, meta=meta
        )

        assert response.data == data
        assert response.pagination.page == 2
        assert response.meta == meta

    def test_response_structure(self):
        """Test that the response has the correct structure."""
        data = ["item1", "item2", "item3"]
        response = PaginatedResponse.create(
            data=data, page=1, page_size=10, total_count=3
        )

        # Check that pagination info is properly nested
        assert hasattr(response, "pagination")
        assert hasattr(response.pagination, "page")
        assert hasattr(response.pagination, "total_count")
        assert hasattr(response.pagination, "has_next")

        # Check that data is accessible
        assert hasattr(response, "data")
        assert len(response.data) == 3

        # Check that meta is accessible
        assert hasattr(response, "meta")
        assert isinstance(response.meta, dict)


class TestPaginationEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_page_size_equals_total_count(self):
        """Test when page size equals total count."""
        pagination = PaginationInfo.create(page=1, page_size=25, total_count=25)

        assert pagination.total_pages == 1
        assert pagination.has_next is False
        assert pagination.end_index == 25

    def test_page_size_greater_than_total_count(self):
        """Test when page size is greater than total count."""
        pagination = PaginationInfo.create(page=1, page_size=50, total_count=25)

        assert pagination.total_pages == 1
        assert pagination.has_next is False
        assert pagination.end_index == 25

    def test_very_large_numbers(self):
        """Test with very large numbers to ensure no overflow issues."""
        pagination = PaginationInfo.create(
            page=1000, page_size=1000, total_count=1000000
        )

        assert pagination.total_pages == 1000
        assert pagination.has_next is False
        assert pagination.has_previous is True
        assert pagination.previous_page == 999
