from typing import Any

from fastid.auth.schemas import OpenID, TokenResponse
from fastid.core.schemas import BaseModel


class LoginResponse(BaseModel):
    token: TokenResponse
    token_raw: dict[str, Any]


class UserinfoResponse(BaseModel):
    userinfo: OpenID
    userinfo_raw: dict[str, Any]
