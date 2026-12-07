from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DemoSettings(BaseSettings):
    provider_url: str = "http://localhost:8012"
    internal_provider_url: str = ""
    redirect_uri: str = "http://localhost:8742/callback"
    client_id: str = ""
    client_secret: str = ""
    session_ttl: int = Field(default=3600, gt=0)

    model_config = SettingsConfigDict(env_prefix="FASTID_DEMO_", env_file=".env.demo", extra="ignore")

    @field_validator("provider_url", "redirect_uri")
    @classmethod
    def validate_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.query or parsed.fragment:
            msg = "Нужен абсолютный HTTP(S) URL без query и fragment"
            raise ValueError(msg)
        if parsed.username or parsed.password:
            msg = "URL не должен содержать credentials"
            raise ValueError(msg)
        return value.rstrip("/")

    @field_validator("internal_provider_url")
    @classmethod
    def validate_internal_url(cls, value: str) -> str:
        return cls.validate_url(value) if value else value

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret)
