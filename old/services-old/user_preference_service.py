from typing import List, Optional, Dict, Any
from datetime import datetime, UTC
from models.user_preference_models import (
    UserDashboardPreference, 
    UserPreferences, 
    DashboardShare,
    DashboardSortOption
)
from models.dashboard_models import Dashboard
from async_mongo_client import engine
from odmantic import ObjectId
import secrets
import logging

logger = logging.getLogger(__name__)

class UserPreferenceService:
    """Service for managing user preferences and dashboard customizations"""
    
    async def pin_dashboard(self, user_id: str, dashboard_id: str) -> UserDashboardPreference:
        """Pin a dashboard for a user"""
        # Check if preference already exists
        existing = await engine.find_one(
            UserDashboardPreference,
            (UserDashboardPreference.user_id == user_id) & 
            (UserDashboardPreference.dashboard_id == dashboard_id)
        )
        
        if existing:
            # Update existing preference
            existing.is_pinned = True
            existing.pinned_at = datetime.now(UTC)
        else:
            # Create new preference
            existing = UserDashboardPreference(
                user_id=user_id,
                dashboard_id=dashboard_id,
                is_pinned=True,
                pinned_at=datetime.now(UTC)
            )
        
        await engine.save(existing)
        return existing
    
    async def unpin_dashboard(self, user_id: str, dashboard_id: str) -> bool:
        """Unpin a dashboard for a user"""
        existing = await engine.find_one(
            UserDashboardPreference,
            (UserDashboardPreference.user_id == user_id) & 
            (UserDashboardPreference.dashboard_id == dashboard_id)
        )
        
        if existing:
            existing.is_pinned = False
            existing.pinned_at = None
            await engine.save(existing)
            return True
        return False
    
    async def get_pinned_dashboard_ids(self, user_id: str) -> List[str]:
        """Get list of pinned dashboard IDs for a user"""
        preferences = await engine.find(
            UserDashboardPreference,
            (UserDashboardPreference.user_id == user_id) & 
            (UserDashboardPreference.is_pinned == True)
        )
        
        # Sort by pinned_at descending (most recently pinned first)
        preferences.sort(key=lambda p: p.pinned_at or datetime.min, reverse=True)
        
        return [pref.dashboard_id for pref in preferences]
    
    async def get_user_dashboard_preferences(self, user_id: str) -> Dict[str, UserDashboardPreference]:
        """Get all dashboard preferences for a user as a dict keyed by dashboard_id"""
        preferences = await engine.find(
            UserDashboardPreference,
            UserDashboardPreference.user_id == user_id
        )
        
        return {pref.dashboard_id: pref for pref in preferences}
    
    async def update_dashboard_preferences(
        self, 
        user_id: str, 
        dashboard_id: str,
        color: Optional[str] = None,
        display_order: Optional[int] = None
    ) -> UserDashboardPreference:
        """Update display preferences for a dashboard"""
        existing = await engine.find_one(
            UserDashboardPreference,
            (UserDashboardPreference.user_id == user_id) & 
            (UserDashboardPreference.dashboard_id == dashboard_id)
        )
        
        if not existing:
            existing = UserDashboardPreference(
                user_id=user_id,
                dashboard_id=dashboard_id
            )
        
        if color is not None:
            existing.color = color
        if display_order is not None:
            existing.display_order = display_order
            
        await engine.save(existing)
        return existing
    
    async def update_dashboard_order(
        self, 
        user_id: str, 
        dashboard_ids: List[str],
        section: str = "all"
    ) -> bool:
        """Update the display order for multiple dashboards"""
        # Get existing preferences
        existing_prefs = await self.get_user_dashboard_preferences(user_id)
        
        # Update order for each dashboard
        for index, dashboard_id in enumerate(dashboard_ids):
            if dashboard_id in existing_prefs:
                pref = existing_prefs[dashboard_id]
                pref.display_order = index
                await engine.save(pref)
            else:
                # Create new preference with order
                pref = UserDashboardPreference(
                    user_id=user_id,
                    dashboard_id=dashboard_id,
                    display_order=index
                )
                await engine.save(pref)
        
        return True
    
    async def get_user_preferences(self, user_id: str) -> UserPreferences:
        """Get or create global user preferences"""
        prefs = await engine.find_one(
            UserPreferences,
            UserPreferences.user_id == user_id
        )
        
        if not prefs:
            # Create default preferences
            prefs = UserPreferences(user_id=user_id)
            await engine.save(prefs)
            
        return prefs
    
    async def update_user_preferences(
        self,
        user_id: str,
        default_sort: Optional[DashboardSortOption] = None,
        default_view: Optional[str] = None,
        show_thumbnails: Optional[bool] = None
    ) -> UserPreferences:
        """Update global user preferences"""
        prefs = await self.get_user_preferences(user_id)
        
        if default_sort is not None:
            prefs.default_sort = default_sort
        if default_view is not None:
            prefs.default_view = default_view
        if show_thumbnails is not None:
            prefs.show_thumbnails = show_thumbnails
            
        await engine.save(prefs)
        return prefs
    
    async def create_dashboard_share(
        self,
        dashboard_id: str,
        created_by: str,
        expires_in_days: Optional[int] = None
    ) -> DashboardShare:
        """Create a shareable link for a dashboard"""
        # Generate secure token
        share_token = secrets.token_urlsafe(32)
        
        share = DashboardShare(
            dashboard_id=dashboard_id,
            share_token=share_token,
            created_by=created_by
        )
        
        if expires_in_days:
            from datetime import timedelta
            share.expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)
        
        await engine.save(share)
        return share
    
    async def get_dashboard_share(self, dashboard_id: str) -> Optional[DashboardShare]:
        """Get active share for a dashboard"""
        share = await engine.find_one(
            DashboardShare,
            (DashboardShare.dashboard_id == dashboard_id) & 
            (DashboardShare.is_active == True)
        )
        
        # Check if expired
        if share and share.expires_at and share.expires_at < datetime.now(UTC):
            share.is_active = False
            await engine.save(share)
            return None
            
        return share
    
    async def get_share_by_token(self, share_token: str) -> Optional[DashboardShare]:
        """Get share by token and increment access count"""
        share = await engine.find_one(
            DashboardShare,
            (DashboardShare.share_token == share_token) & 
            (DashboardShare.is_active == True)
        )
        
        if not share:
            return None
            
        # Check if expired
        if share.expires_at and share.expires_at < datetime.now(UTC):
            share.is_active = False
            await engine.save(share)
            return None
        
        # Increment access count
        share.access_count += 1
        await engine.save(share)
        
        return share
    
    async def revoke_dashboard_share(self, dashboard_id: str) -> bool:
        """Revoke all active shares for a dashboard"""
        shares = await engine.find(
            DashboardShare,
            (DashboardShare.dashboard_id == dashboard_id) & 
            (DashboardShare.is_active == True)
        )
        
        for share in shares:
            share.is_active = False
            await engine.save(share)
            
        return len(shares) > 0

# Singleton instance
user_preference_service = UserPreferenceService()