from typing import Annotated

from fastapi import Depends

from fastid.auth.dependencies import cookie_transport
from fastid.oauth.use_cases import OAuthUseCases
from fastid.security.transport import CookieTransport

OAuthAccountsDep = Annotated[OAuthUseCases, Depends()]
oauth_state_transport = CookieTransport(
    name="fastidoauthstate",
    scheme_name="OAuthStateCookie",
    max_age=600,
    secure=cookie_transport.secure,
)
