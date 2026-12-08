from starlette import status

from fastid.api.exceptions import ClientError


class OAuthProviderNotFoundError(ClientError):
    message = "OAuth provider not found"
    error_code = "oauth_provider_not_found"
    status_code = status.HTTP_400_BAD_REQUEST


class OAuthProviderDisabledError(ClientError):
    message = "OAuth provider disabled"
    error_code = "oauth_provider_disabled"
    status_code = status.HTTP_400_BAD_REQUEST


class OAuthAccountNotFoundError(ClientError):
    message = "OAuth account with this id not found"
    error_code = "oauth_account_not_found"
    status_code = status.HTTP_400_BAD_REQUEST


class OAuthAccountInUseError(ClientError):
    message = "OAuth account is in use"
    error_code = "oauth_account_in_use"
    status_code = status.HTTP_400_BAD_REQUEST


class ProviderNotAllowedError(ClientError):
    message = "This OAuth provider is not allowed"
    error_code = "provider_not_allowed"
    status_code = status.HTTP_400_BAD_REQUEST


class OAuthStateMismatchError(ClientError):
    message = "OAuth state does not match the login request"
    error_code = "oauth_state_mismatch"
    status_code = status.HTTP_400_BAD_REQUEST


class OAuthAccountLinkingRequiredError(ClientError):
    message = "An account with this email already exists. Sign in and connect your OAuth provider in settings."
    error_code = "oauth_account_linking_required"
    status_code = status.HTTP_409_CONFLICT


class OAuthCallbackError(ClientError):
    message = "OAuth authentication failed"
    error_code = "oauth_callback_error"
    status_code = status.HTTP_400_BAD_REQUEST


class OAuthProviderValidationError(ClientError):
    message = "Invalid OAuth provider configuration"
    error_code = "oauth_provider_validation_error"
    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message=message)

    def __str__(self) -> str:
        return self.message


class OAuthProviderAlreadyExistsError(ClientError):
    message = "OAuth provider with this slug already exists"
    error_code = "oauth_provider_already_exists"
    status_code = status.HTTP_409_CONFLICT

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message=message)

    def __str__(self) -> str:
        return self.message
