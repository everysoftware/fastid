from starlette import status

from fastid.api.exceptions import ClientError


class JWTError(Exception):
    pass


class TokenError(JWTError):
    pass


class InvalidTokenTypeError(JWTError):
    pass


class PKCEError(Exception):
    pass


class InvalidPKCEChallengeError(PKCEError):
    pass


class InvalidPKCEVerifierError(PKCEError):
    pass


class RateLimitExceededError(ClientError):
    message = "Too many requests. Please try again later."
    error_code = "rate_limit_exceeded"
    status_code = status.HTTP_429_TOO_MANY_REQUESTS

    def __init__(self, *, retry_after: int) -> None:
        safe_retry = max(1, retry_after)
        super().__init__(headers={"Retry-After": str(safe_retry)})
