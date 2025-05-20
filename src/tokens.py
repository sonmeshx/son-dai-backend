import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidSignatureError, InvalidIssuerError, InvalidTokenError

from fastapi_problem.error import (
    BadRequestProblem,
    ForbiddenProblem,
    NotFoundProblem,
    UnauthorisedProblem,
    UnprocessableProblem,
)
from config import config
from services.auth0_service import auth0_service

class InvalidResourceFormatError(BadRequestProblem):
    title = "Resource has invalid format."


class AuthorizationRequiredError(UnauthorisedProblem):
    title = "Authorization token required."


class InvalidAuthorizationError(UnauthorisedProblem):
    title = "Authorization token invalid."


class InvalidAuthorizationSignatureError(InvalidAuthorizationError):
    # Identical to InvalidAuthorizationError but handled differently internally
    type_ = "invalid-authorization"


class InvalidAuthorizationIssuerError(UnauthorisedProblem):
    # Identical to InvalidAuthorizationError but handled differently internally
    type_ = "invalid-authorization"


class InvalidAuthorizationClaimsError(UnauthorisedProblem):
    # Identical to InvalidAuthorizationError but handled differently internally
    type_ = "invalid-authorization"


class ExpiredAuthorizationError(UnauthorisedProblem):
    title = "Authorization token expired."


class FailedAuthorizationError(UnauthorisedProblem):
    title = "Authorization failed."


class InsufficientPermissionsError(ForbiddenProblem):
    title = "Insufficient permissions."

class RequestValidationFailedError(UnprocessableProblem):
    title = "Request validation error."


class RouteNotFoundError(NotFoundProblem):
    title = "Route not found."


class PrincipalNotFoundError(NotFoundProblem):
    title = "Principal not found."


class ValidationError(UnprocessableProblem):
    type_ = "validation-error"
    title = "Validation error"


class MissingHeaderError(BadRequestProblem):
    title = "Missing header."


class SignatureError(UnauthorisedProblem):
    type_ = "signature-error"
    title = "Signature invalid."


class TokenIntrospector:
    def __init__(self, secret_key: str):
        self.secret_key = secret_key

    async def introspect_token(self, token: str, algorithms: list[str] | None = None) -> dict:
        """Convert authorization token to introspected token.

        Validates the token using either Auth0 JWKS validation or local secret key validation.
        If Auth0 is enabled, it will validate using Auth0's JWKS endpoint.
        Otherwise, it will validate using the local secret key.
        """
        # First try to decode the token without validation to check its format
        try:
            unverified = jwt.decode(token, options={"verify_signature": False})
            is_auth0_token = "iss" in unverified and unverified["iss"].startswith("https://")
        except Exception:
            # If we can't even decode the token, it's invalid
            raise InvalidAuthorizationError("Invalid token format")

        # If it's an Auth0 token and Auth0 is enabled, try Auth0 validation
        if is_auth0_token and config.auth0_enabled:
            auth0_payload = await auth0_service.validate_token(token)
            if auth0_payload:
                # Map Auth0 claims to our standard format
                return {
                    "sub": auth0_payload.get("sub"),
                    "scopes": auth0_payload.get("permissions", []),  # Use permissions from Auth0
                    "exp": auth0_payload.get("exp"),
                    "iat": auth0_payload.get("iat"),
                    "auth0": True,  # Flag to indicate this is an Auth0 token
                    "email": auth0_payload.get("email"),
                    "name": auth0_payload.get("name"),
                    "pg_user_id": auth0_payload.get("pg_user_id"),  # Include PostgreSQL user ID
                    "access_token": token  # Include the access token
                }
            # If Auth0 validation fails, continue with local validation
            
        # Local JWT validation as fallback
        try:
            data = jwt.decode(token, self.secret_key, algorithms=algorithms or ["HS256"], issuer="fndtn")
            # Add access token to local JWT data as well
            data["access_token"] = token
            return data
        except jwt.ExpiredSignatureError:
            raise ExpiredAuthorizationError("Token has expired")
        except jwt.InvalidSignatureError:
            raise InvalidAuthorizationSignatureError("Invalid token signature")
        except jwt.InvalidIssuerError:
            raise InvalidAuthorizationIssuerError("Invalid token issuer")
        except jwt.InvalidTokenError:
            raise InvalidAuthorizationError("Invalid token")
        except Exception as e:
            raise InvalidAuthorizationError(f"Problem with token: {str(e)}")
