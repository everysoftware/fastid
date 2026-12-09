import datetime

from fastid.auth.config import auth_settings
from fastid.security.manager import JWTManager
from fastid.security.schemas import JWTConfig, TokenType
from fastid.settings.utils import runtime_settings

_TOKEN_TTL_KEYS = {
    TokenType.access: "auth.jwt_access_expires_in",
    TokenType.refresh: "auth.jwt_refresh_expires_in",
    TokenType.verify: "auth.jwt_verify_token_expires_in",
}

kwargs = {
    "algorithm": auth_settings.jwt_algorithm,
    "issuer": auth_settings.server_url,
    "key": auth_settings.jwt_key.read_text(),
}
id_kwargs = {
    "algorithm": auth_settings.jwt_id_algorithm,
    "issuer": auth_settings.server_url,
    "private_key": auth_settings.jwt_private_key.read_text(),
    "public_key": auth_settings.jwt_public_key.read_text(),
}

conf = [
    JWTConfig(
        type=TokenType.access, expires_in=datetime.timedelta(seconds=auth_settings.jwt_access_expires_in), **kwargs
    ),
    JWTConfig(
        type=TokenType.refresh, expires_in=datetime.timedelta(seconds=auth_settings.jwt_refresh_expires_in), **kwargs
    ),
    JWTConfig(
        type=TokenType.verify,
        expires_in=datetime.timedelta(seconds=auth_settings.jwt_verify_token_expires_in),
        **kwargs,
    ),
    JWTConfig(type=TokenType.id, **id_kwargs),
]


def _resolve_runtime_ttl(token_type: str) -> datetime.timedelta | None:
    key = _TOKEN_TTL_KEYS.get(TokenType(token_type)) if token_type in TokenType else None
    if key is None:
        return None
    return datetime.timedelta(seconds=runtime_settings.get_int(key))


jwt_backend = JWTManager(*conf, ttl_resolver=_resolve_runtime_ttl)
