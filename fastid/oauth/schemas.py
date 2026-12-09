from collections.abc import MutableMapping, Sequence
from uuid import UUID

from pydantic import Field

from fastid.auth.schemas import DiscoveryDocument, OpenID, ProviderMeta, TokenResponse
from fastid.core.schemas import BaseModel
from fastid.database.schemas import EntityDTO
from fastid.oauth.constants import DEFAULT_CUSTOM_BUTTON_COLOR, DEFAULT_CUSTOM_SCOPES


class OpenIDBearer(OpenID, TokenResponse):
    provider: str


class OAuthAccountBase(BaseModel):
    provider: str

    # Identity
    account_id: str
    email: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    display_name: str | None = None
    picture: str | None = None

    # Access
    access_token: str | None = None
    refresh_token: str | None = None
    expires_in: int | None = None
    scope: str | None = None


class OAuthAccountDTO(EntityDTO, OAuthAccountBase):
    user_id: UUID


class InspectProviderResponse(BaseModel):
    meta: ProviderMeta
    discovery: DiscoveryDocument
    login_url: str


class UIProviderMetaEntry(BaseModel):
    name: str
    title: str
    display_name: str = ""
    icon: str = ""
    icon_url: str | None = None
    color: str = DEFAULT_CUSTOM_BUTTON_COLOR
    button_color: str = DEFAULT_CUSTOM_BUTTON_COLOR
    is_custom: bool = False
    authorization_url: str
    revoke_url: str
    enabled: bool = True

    def model_post_init(self, __context: object) -> None:
        if not self.display_name:
            self.display_name = self.title
        if not self.button_color:
            self.button_color = self.color


class UIProviderMeta(BaseModel):
    providers: MutableMapping[str, UIProviderMetaEntry] = Field(default_factory=dict)

    @property
    def enabled_providers(self) -> Sequence[UIProviderMetaEntry]:
        return [meta for meta in self.providers.values() if meta.enabled]

    @property
    def any_enabled(self) -> bool:
        return any(meta.enabled for meta in self.providers.values())


class OAuthProviderDTO(EntityDTO):
    name: str
    enabled: bool = False
    client_id: str = ""
    has_secret: bool = False
    display_name: str | None = None
    is_custom: bool = False
    issuer_url: str | None = None
    authorization_url: str | None = None
    token_url: str | None = None
    userinfo_url: str | None = None
    jwks_uri: str | None = None
    scopes: str | None = None
    use_pkce: bool = True
    icon_url: str | None = None
    button_color: str | None = None
    token_mapping: dict[str, str] | None = None
    userinfo_mapping: dict[str, str] | None = None


class BuiltinOAuthProviderUpdate(BaseModel):
    enabled: bool = False
    client_id: str = ""
    client_secret: str = ""


class CustomOAuthProviderPayload(BaseModel):
    name: str
    display_name: str
    enabled: bool = True
    client_id: str
    client_secret: str = ""
    issuer_url: str | None = None
    authorization_url: str | None = None
    token_url: str | None = None
    userinfo_url: str | None = None
    jwks_uri: str | None = None
    scopes: str = DEFAULT_CUSTOM_SCOPES
    use_pkce: bool = True
    icon_url: str | None = None
    button_color: str | None = None
    token_mapping: dict[str, str] | None = None
    userinfo_mapping: dict[str, str] | None = None


class ValidatedCustomProviderFields(BaseModel):
    display_name: str
    client_id: str
    issuer_url: str | None
    authorization_url: str | None
    token_url: str | None
    userinfo_url: str | None
    jwks_uri: str | None
    scopes: str
    icon_url: str | None
    button_color: str
    token_mapping: dict[str, str] | None = None
    userinfo_mapping: dict[str, str] | None = None
