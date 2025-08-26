import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from src.routes.dashboards import delete_dashboard


@pytest.mark.asyncio
async def test_delete_dashboard_success():
    """Test successful dashboard deletion"""
    # Mock session
    mock_session = AsyncMock()
    
    # Mock user
    mock_user = MagicMock()
    mock_user.id = 1
    
    # Mock dashboard with tiles
    mock_dashboard = MagicMock()
    mock_dashboard.id = 123
    mock_dashboard.name = "Test Dashboard"
    mock_dashboard.owner_id = 1
    mock_dashboard.organization_id = 1
    mock_dashboard.tiles = [
        MagicMock(dashboard_id=123, tile_id=1),
        MagicMock(dashboard_id=123, tile_id=2)
    ]
    
    # Mock user service
    mock_user_service = AsyncMock()
    mock_user_service.is_user_in_organization.return_value = True
    
    # Mock the select query result
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_dashboard
    mock_session.execute.return_value = mock_result
    
    # Test the delete function
    result = await delete_dashboard(
        dashboard_id=123,
        session=mock_session,
        user=mock_user
    )
    
    # Verify the result
    assert result["message"] == "Dashboard deleted successfully"
    assert result["dashboard_id"] == 123
    assert result["tile_associations_removed"] == 2
    assert "Tiles and other associated entities have been preserved" in result["note"]
    
    # Verify the dashboard was deleted
    mock_session.delete.assert_called_once_with(mock_dashboard)
    mock_session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_delete_dashboard_not_found():
    """Test dashboard deletion when dashboard doesn't exist"""
    mock_session = AsyncMock()
    mock_user = MagicMock()
    mock_user.id = 1
    
    # Mock empty result
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_session.execute.return_value = mock_result
    
    with pytest.raises(HTTPException) as exc_info:
        await delete_dashboard(
            dashboard_id=999,
            session=mock_session,
            user=mock_user
        )
    
    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Dashboard not found"


@pytest.mark.asyncio
async def test_delete_dashboard_unauthorized():
    """Test dashboard deletion when user is not the owner"""
    mock_session = AsyncMock()
    mock_user = MagicMock()
    mock_user.id = 1
    
    # Mock dashboard owned by different user
    mock_dashboard = MagicMock()
    mock_dashboard.id = 123
    mock_dashboard.owner_id = 999  # Different owner
    mock_dashboard.tiles = []
    
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_dashboard
    mock_session.execute.return_value = mock_result
    
    with pytest.raises(HTTPException) as exc_info:
        await delete_dashboard(
            dashboard_id=123,
            session=mock_session,
            user=mock_user
        )
    
    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Only the dashboard owner can delete the dashboard" 