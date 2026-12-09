from starlette import status

from fastid.api.exceptions import ClientError, UnauthorizedError


class UserAlreadyExistsError(ClientError):
    message = "User with this email already exists"
    error_code = "user_already_exists"
    status_code = status.HTTP_400_BAD_REQUEST


class UserIDNotFoundError(ClientError):
    message = "User with this id not found"
    error_code = "user_not_found"
    status_code = status.HTTP_404_NOT_FOUND


class NoPermissionError(ClientError):
    message = "You don't have permission to do this"
    error_code = "no_permission"
    status_code = status.HTTP_403_FORBIDDEN


class NotSupportedResponseTypeError(ClientError):
    message = "Response type must be 'code'"
    error_code = "not_supported_response_type"
    status_code = status.HTTP_400_BAD_REQUEST


class NotSupportedGrantError(UnauthorizedError):
    message = "Grant type must be 'password', 'authorization_code' or 'refresh_token'"
    error_code = "not_supported_grant"


class EmailNotFoundError(UnauthorizedError):
    message = "User with this email not found"
    error_code = "user_email_not_found"


class WrongPasswordError(UnauthorizedError):
    message = "Wrong password"
    error_code = "wrong_password"


class NoTokenProvidedError(UnauthorizedError):
    message = "No access token provided"
    error_code = "no_token_provided"


class InvalidTokenError(UnauthorizedError):
    message = "Invalid token"
    error_code = "invalid_token"


class InvalidTokenTypeError(UnauthorizedError):
    error_code = "invalid_token_type"


class InvalidConsentError(ClientError):
    message = "Invalid or expired consent request"
    error_code = "invalid_request"
    status_code = status.HTTP_400_BAD_REQUEST


class InvalidScopeError(ClientError):
    message = "Unsupported permissions requested"
    error_code = "invalid_scope"
    status_code = status.HTTP_400_BAD_REQUEST


class InvalidTOTPCodeError(ClientError):
    message = "Invalid verification code"
    error_code = "invalid_totp_code"
    status_code = status.HTTP_400_BAD_REQUEST


class TOTPNotEnabledError(ClientError):
    message = "Two-factor authentication is not enabled"
    error_code = "totp_not_enabled"
    status_code = status.HTTP_400_BAD_REQUEST


class TOTPAlreadyEnabledError(ClientError):
    message = "Two-factor authentication is already enabled"
    error_code = "totp_already_enabled"
    status_code = status.HTTP_400_BAD_REQUEST


class InvalidMFAChallengeError(UnauthorizedError):
    message = "Invalid or expired two-factor authentication session"
    error_code = "invalid_mfa_challenge"


class PasskeyNotFoundError(ClientError):
    message = "Passkey not found"
    error_code = "passkey_not_found"
    status_code = status.HTTP_404_NOT_FOUND


class PasskeyChallengeExpiredError(ClientError):
    message = "Passkey challenge expired or invalid"
    error_code = "passkey_challenge_expired"
    status_code = status.HTTP_400_BAD_REQUEST


class PasskeyVerificationError(ClientError):
    message = "Passkey verification failed"
    error_code = "passkey_verification_failed"
    status_code = status.HTTP_400_BAD_REQUEST


class PasskeyAlreadyRegisteredError(ClientError):
    message = "This passkey is already registered"
    error_code = "passkey_already_registered"
    status_code = status.HTTP_409_CONFLICT


class PermissionNotFoundError(ClientError):
    message = "Permission not found"
    error_code = "permission_not_found"
    status_code = status.HTTP_404_NOT_FOUND


class PermissionAlreadyExistsError(ClientError):
    message = "Permission already exists"
    error_code = "permission_already_exists"
    status_code = status.HTTP_409_CONFLICT


class RoleNotFoundError(ClientError):
    message = "Role not found"
    error_code = "role_not_found"
    status_code = status.HTTP_404_NOT_FOUND


class RoleAlreadyExistsError(ClientError):
    message = "Role already exists"
    error_code = "role_already_exists"
    status_code = status.HTTP_409_CONFLICT
