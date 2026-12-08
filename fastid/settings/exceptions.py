from starlette import status

from fastid.api.exceptions import ClientError


class SettingsClientError(ClientError):
    def __init__(self, message: str | None = None) -> None:
        super().__init__(message=message)

    def __str__(self) -> str:
        return self.message


class SettingValidationError(SettingsClientError):
    message = "Invalid setting value"
    error_code = "invalid_setting_value"
    status_code = status.HTTP_400_BAD_REQUEST


class BackgroundUploadError(SettingsClientError):
    message = "Invalid background image upload"
    error_code = "invalid_background_upload"
    status_code = status.HTTP_400_BAD_REQUEST


class AuthFeatureDisabledError(SettingsClientError):
    message = "This authentication feature is disabled by the administrator"
    error_code = "auth_feature_disabled"
    status_code = status.HTTP_403_FORBIDDEN


class PasswordPolicyError(SettingsClientError):
    message = "Password does not meet the configured security policy"
    error_code = "password_policy_violation"
    status_code = status.HTTP_400_BAD_REQUEST
