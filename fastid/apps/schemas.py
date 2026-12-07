import secrets
from urllib.parse import urlsplit

from pydantic import HttpUrl, TypeAdapter, field_validator

from fastid.apps.exceptions import InvalidClientCredentialsError, InvalidRedirectURIError
from fastid.core.schemas import BaseModel
from fastid.database.schemas import EntityDTO


class AppBranding(BaseModel):
    logo_url: str | None = None
    description: str | None = None
    homepage_url: str | None = None
    privacy_policy_url: str | None = None
    terms_of_service_url: str | None = None

    @field_validator("logo_url", "homepage_url", "privacy_policy_url", "terms_of_service_url")
    @classmethod
    def validate_branding_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value.startswith("/") and not value.startswith("//") and "\\" not in value and not urlsplit(value).scheme:
            return value
        TypeAdapter(HttpUrl).validate_python(value)
        return value


class AppBase(AppBranding):
    name: str
    slug: str
    redirect_uris: str
    is_active: bool = True


class AppDTO(EntityDTO, AppBase):
    client_id: str
    client_secret: str


class ClientSnapshot(AppDTO):
    def verify_secret(self, client_secret: str) -> None:
        if not self.is_active or not secrets.compare_digest(client_secret, self.client_secret):
            raise InvalidClientCredentialsError

    def verify_redirect_uri(self, redirect_uri: str) -> None:
        if not self.is_active:
            raise InvalidClientCredentialsError
        if redirect_uri not in self.redirect_uris.split(";"):
            raise InvalidRedirectURIError


class AppCreate(AppBase):
    client_id: str | None = None
    client_secret: str | None = None


class AppUpdate(AppBranding):
    name: str | None = None
    slug: str | None = None
    redirect_uris: str | None = None
    is_active: bool | None = None
    client_id: str | None = None
    client_secret: str | None = None
