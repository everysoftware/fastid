from sqlalchemy import ColumnElement, and_, func

from fastid.auth.models import User, UserPasskey, UserRecoveryCode, UserTOTP
from fastid.database.repository import SQLAlchemyRepository
from fastid.database.specification import ClauseSpecification
from fastid.database.utils import EntityID, parse_id


class UserRepository(SQLAlchemyRepository[User]):
    model_type = User


class UserTOTPRepository(SQLAlchemyRepository[UserTOTP]):
    model_type = UserTOTP


class UserRecoveryCodeRepository(SQLAlchemyRepository[UserRecoveryCode]):
    model_type = UserRecoveryCode


class UserPasskeyRepository(SQLAlchemyRepository[UserPasskey]):
    model_type = UserPasskey


class EmailUserSpecification(ClauseSpecification):
    def __init__(self, email: str) -> None:
        self.email = email

    def to_clause(self) -> ColumnElement[bool]:
        return and_(func.lower(User.email) == self.email.strip().lower(), User.is_active.is_(True))


class TOTPByUserSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserTOTP.user_id == self.user_id


class RecoveryCodeByUserSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserRecoveryCode.user_id == self.user_id


class RecoveryCodeByHashSpecification(ClauseSpecification):
    def __init__(self, code_hash: str) -> None:
        self.code_hash = code_hash

    def to_clause(self) -> ColumnElement[bool]:
        return UserRecoveryCode.code_hash == self.code_hash


class UnusedRecoveryCodeSpecification(ClauseSpecification):
    def to_clause(self) -> ColumnElement[bool]:
        return UserRecoveryCode.used_at.is_(None)


class PasskeyByUserSpecification(ClauseSpecification):
    def __init__(self, user_id: EntityID) -> None:
        self.user_id = parse_id(user_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserPasskey.user_id == self.user_id


class PasskeyByIDSpecification(ClauseSpecification):
    def __init__(self, passkey_id: EntityID) -> None:
        self.passkey_id = parse_id(passkey_id)

    def to_clause(self) -> ColumnElement[bool]:
        return UserPasskey.id == self.passkey_id


class PasskeyByCredentialIDSpecification(ClauseSpecification):
    def __init__(self, credential_id: str) -> None:
        self.credential_id = credential_id

    def to_clause(self) -> ColumnElement[bool]:
        return UserPasskey.credential_id == self.credential_id
