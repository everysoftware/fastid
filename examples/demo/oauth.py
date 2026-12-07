# ruff: noqa: RUF001, RUF003
import base64
import hashlib
import time
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from jwt import PyJWK

from examples.demo.config import DemoSettings

DISCOVERY_TTL = 300


class OAuthError(Exception):
    pass


class OAuthClient:
    def __init__(self, settings: DemoSettings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client
        self.document: dict[str, Any] = {}
        self.loaded_at = 0.0

    async def request(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        if self.settings.internal_provider_url:
            # Меняем только транспортный адрес своего provider; issuer остаётся публичным.
            public = self.settings.provider_url
            if url == public or url.startswith(public + "/"):
                url = self.settings.internal_provider_url + url[len(public) :]
        try:
            response = await self.client.request(method, url, **kwargs)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Не выводить тело ответа, токены или client secret в сообщение об ошибке.
            msg = "FastID не ответил корректно. Проверьте подключение и настройки приложения."
            raise OAuthError(msg) from exc
        if not isinstance(data, dict):
            msg = "FastID вернул ответ неожиданного формата."
            raise OAuthError(msg)
        return data

    async def discovery(self) -> dict[str, Any]:
        if self.document and time.monotonic() - self.loaded_at < DISCOVERY_TTL:
            return self.document
        document = await self.request("GET", f"{self.settings.provider_url}/.well-known/openid-configuration")
        if document.get("issuer", "").rstrip("/") != self.settings.provider_url:
            msg = "Issuer FastID не совпадает с FASTID_DEMO_PROVIDER_URL."
            raise OAuthError(msg)
        # Секреты и bearer-токены отправляются только на тот же origin, что и настроенный FastID.
        expected = urlsplit(self.settings.provider_url)
        for name in ("authorization_endpoint", "token_endpoint", "userinfo_endpoint", "jwks_uri"):
            value = urlsplit(document.get(name, ""))
            if (value.scheme, value.netloc) != (expected.scheme, expected.netloc) or value.username or value.fragment:
                msg = "Discovery содержит недопустимый адрес endpoint."
                raise OAuthError(msg)
        self.document = document
        self.loaded_at = time.monotonic()
        return document

    async def authorization_url(self, state: str, verifier: str, scopes: list[str]) -> str:
        metadata = await self.discovery()
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return (
            str(metadata["authorization_endpoint"])
            + "?"
            + urlencode(
                {
                    "response_type": "code",
                    "client_id": self.settings.client_id,
                    "redirect_uri": self.settings.redirect_uri,
                    "scope": " ".join(scopes),
                    "state": state,
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                }
            )
        )

    async def token(self, **data: str) -> dict[str, Any]:
        metadata = await self.discovery()
        result = await self.request(
            "POST",
            metadata["token_endpoint"],
            data={
                "client_id": self.settings.client_id,
                "client_secret": self.settings.client_secret,
                **data,
            },
        )
        if not isinstance(result.get("access_token"), str) or not result["access_token"]:
            msg = "FastID не выдал access token."
            raise OAuthError(msg)
        return result

    async def userinfo(self, access_token: str) -> dict[str, Any]:
        metadata = await self.discovery()
        return await self.request(
            "GET", metadata["userinfo_endpoint"], headers={"Authorization": f"Bearer {access_token}"}
        )

    def verify_id_token(self, token: str, jwks: dict[str, Any], issuer: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256":
                msg = "Неподдерживаемый алгоритм ID token."
                raise OAuthError(msg)
            keys = [
                key
                for key in jwks["keys"]
                if key.get("kty") == "RSA" and key.get("use", "sig") == "sig" and key.get("alg", "RS256") == "RS256"
            ]
            if header.get("kid"):
                keys = [key for key in keys if key.get("kid") == header["kid"]]
            # FastID также выпускает ID token без kid: допустим единственный signing key.
            if len(keys) != 1:
                msg = "Не удалось выбрать ключ проверки ID token."
                raise OAuthError(msg)
            return dict(
                jwt.decode(
                    token,
                    PyJWK.from_dict(keys[0]).key,
                    algorithms=["RS256"],
                    audience=self.settings.client_id,
                    issuer=issuer,
                    options={"require": ["exp", "iat", "sub", "aud", "iss"]},
                )
            )
        except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
            msg = "ID token не прошёл проверку подписи, issuer, audience или срока действия."
            raise OAuthError(msg) from exc

    async def validated_claims(self, tokens: dict[str, Any], *, require_id: bool = False) -> dict[str, Any]:
        if not tokens.get("id_token"):
            if require_id and "openid" in tokens.get("scope", "").split():
                message = "FastID не выдал ID token для подтверждённого openid."
                raise OAuthError(message)
            return {}
        metadata = await self.discovery()
        jwks = await self.request("GET", metadata["jwks_uri"])
        return self.verify_id_token(tokens["id_token"], jwks, metadata["issuer"])
