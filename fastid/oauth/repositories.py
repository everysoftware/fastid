from typing import Any

from sqlalchemy import ColumnElement

from fastid.database.repository import SQLAlchemyRepository
from fastid.database.specification import ClauseSpecification, Specification
from fastid.database.utils import EntityID, parse_id
from fastid.oauth.models import OAuthAccount, OAuthProvider


class OAuthAccountRepository(SQLAlchemyRepository[OAuthAccount]):
    model_type = OAuthAccount


class OAuthProviderRepository(SQLAlchemyRepository[OAuthProvider]):
    model_type = OAuthProvider


class OAuthProviderNameSpecification(ClauseSpecification):
    def __init__(self, name: str) -> None:
        self.name = name

    def to_clause(self) -> ColumnElement[bool]:
        return OAuthProvider.name == self.name


class EnabledOAuthProvidersSpecification(ClauseSpecification):
    def to_clause(self) -> ColumnElement[bool]:
        return OAuthProvider.enabled.is_(True)


class CustomOAuthProvidersSpecification(ClauseSpecification):
    def __init__(self, *, is_custom: bool = True) -> None:
        self.is_custom = is_custom

    def to_clause(self) -> ColumnElement[bool]:
        return OAuthProvider.is_custom.is_(self.is_custom)


class UserAccountSpecification(Specification):
    def __init__(self, user_id: EntityID, provider: str) -> None:
        self.user_id = parse_id(user_id)
        self.provider = provider

    def apply(self, stmt: Any) -> Any:
        return stmt.where(
            OAuthAccount.user_id == self.user_id,
            OAuthAccount.provider == self.provider,
        )


class UserAccountPageSpecification(Specification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def apply(self, stmt: Any) -> Any:
        return stmt.where(OAuthAccount.user_id == self.user_id)


class ProviderAccountSpecification(Specification):
    def __init__(self, provider: str, account_id: str) -> None:
        self.account_id = account_id
        self.provider = provider

    def apply(self, stmt: Any) -> Any:
        return stmt.where(
            OAuthAccount.provider == self.provider,
            OAuthAccount.account_id == self.account_id,
        )
