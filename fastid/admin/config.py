from pydantic import field_validator
from pydantic_settings import SettingsConfigDict

from fastid.core.schemas import ENV_PREFIX, BaseSettings


class AdminSettings(BaseSettings):
    email: str = "admin@fastid.com"
    password: str | None = None

    @field_validator("password")
    @classmethod
    def normalize_empty_password(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            return None
        return value

    model_config = SettingsConfigDict(env_prefix=f"{ENV_PREFIX}admin_")


admin_settings = AdminSettings()
