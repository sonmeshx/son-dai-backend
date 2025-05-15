import logging
from typing import Dict, Any, Optional, List
from urllib.parse import quote_plus
import json
from authlib.integrations.starlette_client import OAuth
from authlib.integrations.base_client import OAuthError
from starlette.config import Config
from starlette.requests import Request
from auth0.authentication import GetToken
from auth0.management import Auth0
from config import config as app_config
from uuid import UUID
import jwt
from jwt.jwks_client import PyJWKClient
import httpx
from services.user_mapping_service import user_mapping_service

logger = logging.getLogger(__name__)

class Auth0Service:
    """Service for handling Auth0 authentication using the official SDK"""
    
    def __init__(self):
        self.domain = app_config.auth0_domain
        self.client_id = app_config.auth0_client_id
        self.client_secret = app_config.auth0_client_secret
        self.audience = app_config.auth0_audience
        
        if app_config.auth0_enabled and self.domain:
            # Initialize Auth0 API clients
            self.auth_client = GetToken(self.domain, self.client_id)
            self.mgmt_api = None  # Lazily initialized when needed
    
    async def get_management_api(self):
        """
        Get the Auth0 Management API client
        
        Lazily initializes and caches the client with a valid token
        """
        if not app_config.auth0_enabled:
            return None
            
        if self.mgmt_api is None:
            # Get a token for the Management API
            token = await self.get_management_token()
            if token:
                try:
                    self.mgmt_api = Auth0(self.domain, token)
                except Exception as e:
                    logger.error(f"Error initializing Auth0 Management API client: {e}")
                    return None
            else:
                return None
                
        return self.mgmt_api
    
    async def get_management_token(self) -> Optional[str]:
        """
        Get a token for the Auth0 Management API
        """
        if not app_config.auth0_enabled:
            return None
            
        try:
            # Use the Client Credentials grant to get a token
            token_data = self.auth_client.client_credentials(
                client_id=self.client_id,
                client_secret=self.client_secret,
                audience=f'https://{self.domain}/api/v2/'
            )
            return token_data.get('access_token')
        except Exception as e:
            logger.error(f"Error getting Auth0 Management API token: {e}")
            return None
    
    async def validate_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Validate an Auth0 token using introspection and map to PostgreSQL user
        
        Args:
            token: The access token to validate
            
        Returns:
            Dict containing token claims and pg_user_id if valid, None otherwise
        """
        if not app_config.auth0_enabled:
            return None
            
        try:
            # Use Auth0's introspection endpoint
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"https://{self.domain}/oauth/introspect",
                    data={
                        "token": token,
                        "client_id": self.client_id,
                        "client_secret": self.client_secret
                    }
                )
                
                if response.status_code != 200:
                    logger.error(f"Token introspection failed: {response.text}")
                    return None
                    
                data = response.json()
                
                # Check if token is active
                if not data.get("active", False):
                    logger.warning("Token is not active")
                    return None
                
                # Get Auth0 user ID from token
                auth0_id = data.get("sub")
                if not auth0_id:
                    logger.error("No subject claim in token")
                    return None
                    
                # Map Auth0 user to PostgreSQL user
                pg_user_id = await user_mapping_service.get_pg_user_id(auth0_id, token)
                if not pg_user_id:
                    logger.error(f"Could not map Auth0 user {auth0_id} to PostgreSQL user")
                    return None
                    
                # Return token data with PostgreSQL user ID
                return {
                    "sub": auth0_id,
                    "pg_user_id": pg_user_id,
                    "scope": data.get("scope", "").split(),
                    "exp": data.get("exp"),
                    "iat": data.get("iat"),
                    "aud": data.get("aud"),
                    "iss": data.get("iss")
                }
                
        except Exception as e:
            logger.error(f"Token validation error: {e}")
            return None
    
    async def get_user_info(self, token: str) -> Dict[str, Any]:
        """
        Get user information from Auth0 userinfo endpoint
        
        Args:
            token: Valid access token
            
        Returns:
            Dictionary with user profile information
        """
        if not app_config.auth0_enabled:
            return {}
            
        client = self.get_oauth_client()
        if not client:
            return {}
            
        try:
            return await client.parse_id_token(client, token)
        except Exception as e:
            logger.error(f"Error getting user info: {e}")
            return {}
    
    async def get_user_organizations(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Get organizations for a user from Auth0
        
        Args:
            user_id: Auth0 user ID
            
        Returns:
            List of organizations the user belongs to
        """
        if not app_config.auth0_enabled:
            return []
            
        mgmt_api = await self.get_management_api()
        if not mgmt_api:
            return []
            
        try:
            # Get user's organization memberships
            # This will depend on how you've set up organizations in Auth0
            # Example using the Auth0 Python SDK:
            orgs = mgmt_api.organizations.get_organizations_by_user_id(user_id)
            
            # Convert to a standard format
            return [
                {
                    "id": org.get("id"),
                    "name": org.get("name"),
                    "display_name": org.get("display_name")
                }
                for org in orgs
            ]
        except Exception as e:
            logger.error(f"Error getting user organizations: {e}")
            return []
    
    async def refresh_token(self, refresh_token: str) -> Dict[str, Any]:
        """
        Refresh an access token using a refresh token
        
        Args:
            refresh_token: The refresh token
            
        Returns:
            Dictionary with new tokens
        """
        if not app_config.auth0_enabled:
            return {}
            
        try:
            # Use the Auth0 SDK to refresh the token
            refresh_data = self.auth_client.refresh_token(
                client_id=self.client_id,
                client_secret=self.client_secret,
                refresh_token=refresh_token
            )
            return refresh_data
        except Exception as e:
            logger.error(f"Error refreshing token: {e}")
            return {}

# Create a singleton instance
auth0_service = Auth0Service() 