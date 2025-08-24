from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from src.main import app
from src.models.sql_models import Organization, User, UserOrganization


@pytest.fixture
def client():
    """Create a test client for the FastAPI application"""
    return TestClient(app)


@pytest.fixture
def mock_user():
    """Mock user for testing"""
    return User(
        id=1, email="test@example.com", username="testuser", full_name="Test User"
    )


@pytest.fixture
def mock_organization():
    """Mock organization for testing"""
    return Organization(
        id=1, name="Test Organization", logo_url="https://example.com/logo.png"
    )


@pytest.fixture
def mock_user_organization():
    """Mock user organization relationship for testing"""
    return UserOrganization(
        id=1,
        user_id=1,
        organization_id=1,
        role="member",
        joined_at="2024-01-01T00:00:00Z",
    )


class TestJoinOrganization:
    """Test cases for the join organization endpoint"""

    @patch("src.routes.organizations.get_current_user")
    @patch("src.routes.organizations.OrganizationRepository")
    @patch("src.routes.organizations.UserRepository")
    async def test_join_organization_success(
        self,
        mock_user_repo_class,
        mock_org_repo_class,
        mock_get_current_user,
        client,
        mock_user,
        mock_organization,
        mock_user_organization,
    ):
        """Test successful organization join"""
        # Mock dependencies
        mock_get_current_user.return_value = mock_user

        mock_org_repo = AsyncMock()
        mock_org_repo.get.return_value = mock_organization
        mock_org_repo_class.return_value = mock_org_repo

        mock_user_repo = AsyncMock()
        mock_user_repo.is_user_in_organization.return_value = False
        mock_user_repo.add_user_to_organization.return_value = mock_user_organization
        mock_user_repo_class.return_value = mock_user_repo

        # Make request
        response = client.post(
            "/api/v1/organizations/1/join",
            headers={"Authorization": "Bearer test-token"},
        )

        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Successfully joined organization 'Test Organization'"
        assert data["organization_id"] == 1
        assert data["user_id"] == 1
        assert data["role"] == "member"

    @patch("src.routes.organizations.get_current_user")
    @patch("src.routes.organizations.OrganizationRepository")
    async def test_join_organization_not_found(
        self, mock_org_repo_class, mock_get_current_user, client, mock_user
    ):
        """Test joining non-existent organization"""
        # Mock dependencies
        mock_get_current_user.return_value = mock_user

        mock_org_repo = AsyncMock()
        mock_org_repo.get.return_value = None
        mock_org_repo_class.return_value = mock_org_repo

        # Make request
        response = client.post(
            "/api/v1/organizations/999/join",
            headers={"Authorization": "Bearer test-token"},
        )

        # Assertions
        assert response.status_code == 404
        assert response.json()["detail"] == "Organization not found"

    @patch("src.routes.organizations.get_current_user")
    @patch("src.routes.organizations.OrganizationRepository")
    @patch("src.routes.organizations.UserRepository")
    async def test_join_organization_already_member(
        self,
        mock_user_repo_class,
        mock_org_repo_class,
        mock_get_current_user,
        client,
        mock_user,
        mock_organization,
    ):
        """Test joining organization when user is already a member"""
        # Mock dependencies
        mock_get_current_user.return_value = mock_user

        mock_org_repo = AsyncMock()
        mock_org_repo.get.return_value = mock_organization
        mock_org_repo_class.return_value = mock_org_repo

        mock_user_repo = AsyncMock()
        mock_user_repo.is_user_in_organization.return_value = True
        mock_user_repo_class.return_value = mock_user_repo

        # Make request
        response = client.post(
            "/api/v1/organizations/1/join",
            headers={"Authorization": "Bearer test-token"},
        )

        # Assertions
        assert response.status_code == 400
        assert (
            response.json()["detail"] == "User is already a member of this organization"
        )


class TestCreateOrganization:
    """Test cases for the create organization endpoint"""

    @patch("src.routes.organizations.get_current_user")
    @patch("src.routes.organizations.OrganizationRepository")
    @patch("src.routes.organizations.UserRepository")
    async def test_create_organization_success(
        self,
        mock_user_repo_class,
        mock_org_repo_class,
        mock_get_current_user,
        client,
        mock_user,
        mock_organization,
    ):
        """Test successful organization creation"""
        # Mock dependencies
        mock_get_current_user.return_value = mock_user

        mock_org_repo = AsyncMock()
        mock_org_repo.get_by_name.return_value = None
        mock_org_repo.create.return_value = mock_organization
        mock_org_repo_class.return_value = mock_org_repo

        mock_user_repo = AsyncMock()
        mock_user_repo.add_user_to_organization.return_value = AsyncMock()
        mock_user_repo_class.return_value = mock_user_repo

        # Make request
        response = client.post(
            "/api/v1/organizations/",
            json={
                "name": "Test Organization",
                "logo_url": "https://example.com/logo.png",
            },
            headers={"Authorization": "Bearer test-token"},
        )

        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Test Organization"
        assert data["logo_url"] == "https://example.com/logo.png"


class TestListOrganizations:
    """Test cases for the list organizations endpoint"""

    @patch("src.routes.organizations.get_current_user")
    @patch("src.routes.organizations.UserRepository")
    async def test_list_organizations_success(
        self,
        mock_user_repo_class,
        mock_get_current_user,
        client,
        mock_user,
        mock_organization,
    ):
        """Test successful organization listing"""
        # Mock dependencies
        mock_get_current_user.return_value = mock_user

        mock_user_repo = AsyncMock()
        mock_user_repo.get_user_organizations.return_value = [mock_organization]
        mock_user_repo_class.return_value = mock_user_repo

        # Make request
        response = client.get(
            "/api/v1/organizations/?page=1&page_size=10",
            headers={"Authorization": "Bearer test-token"},
        )

        # Assertions
        assert response.status_code == 200
        data = response.json()
        assert data["data"][0]["name"] == "Test Organization"
        assert data["total_count"] == 1
        assert data["page"] == 1
        assert data["page_size"] == 10
