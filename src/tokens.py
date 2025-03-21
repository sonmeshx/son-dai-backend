import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidSignatureError, InvalidIssuerError, InvalidTokenError

from fastapi_problem.error import (
    BadRequestProblem,
    ForbiddenProblem,
    NotFoundProblem,
    UnauthorisedProblem,
    UnprocessableProblem,
)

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

        Useful to validate that a user token is still active.
        """
        try:
            data = jwt.decode(token, self.secret_key, algorithms=algorithms or ["HS256"], issuer="fndtn")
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

        return data
