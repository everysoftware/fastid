from pydantic import EmailStr
from pydantic_settings import SettingsConfigDict

from fastid.core.schemas import BaseSettings


class LegalSettings(BaseSettings):
    operator_name: str = "Ivan Stasevich"
    contact_email: EmailStr = "fastid@evsoft.dev"
    updated_on: str = "5 December 2026"
    is_draft: bool = True

    model_config = SettingsConfigDict(env_prefix="fastid_legal_", extra="ignore")


legal_settings = LegalSettings()
