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
from services.postgres_service import postgres_service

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
            # Initialize JWKS client
            self.jwks_client = PyJWKClient(f"https://{self.domain}/.well-known/jwks.json")
    
    async def validate_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Validate an Auth0 token using JWKS and map to a local user ID.
        If no mapping exists, create one.
        
        Args:
            token: The access token to validate
            
        Returns:
            Dict containing token claims and local user ID if valid, None otherwise
        """
        if not app_config.auth0_enabled:
            return None
            
        try:
            # Get the signing key from JWKS
            signing_key = self.jwks_client.get_signing_key_from_jwt(token).key
            
            # Decode and verify the token
            payload = jwt.decode(
                token,
                signing_key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=f"https://{self.domain}/"
            )
            
            # Get Auth0 user ID from token
            auth0_id = payload.get("sub")
            if not auth0_id:
                logger.error("No subject claim in token")
                return None
                
            # Try to get existing mapping
            local_user_id = await user_mapping_service.get_pg_user_id(auth0_id, token)
            
            # If no mapping exists, create one
            if not local_user_id:
                logger.info(f"No mapping found for Auth0 user {auth0_id}, creating new mapping")
                # Create a new mapping using the Auth0 ID as the local ID
                local_user_id = auth0_id
                # Store the mapping
                await user_mapping_service.get_pg_user_id(auth0_id, token)  # This will create the mapping
                
            # Return token data with local user ID
            return {
                "sub": auth0_id,
                "pg_user_id": local_user_id,  # Using the same ID for now
                "scope": payload.get("scope", "").split(),
                "exp": payload.get("exp"),
                "iat": payload.get("iat"),
                "aud": payload.get("aud"),
                "iss": payload.get("iss"),
                "permissions": payload.get("permissions", []),
                "email": payload.get("email"),
                "name": payload.get("name")
            }
                
        except jwt.ExpiredSignatureError:
            logger.warning("Token has expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.error(f"Invalid token: {e}")
            return None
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
    

# Create a singleton instance
auth0_service = Auth0Service() 