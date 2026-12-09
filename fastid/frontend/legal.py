from pydantic import EmailStr
from pydantic_settings import SettingsConfigDict

from fastid.core.schemas import BaseSettings


class LegalSettings(BaseSettings):
    operator_name: str = "Acme Identity Inc."
    contact_email: EmailStr = "privacy@example.com"
    updated_on: str = "1 January 2026"
    is_draft: bool = True

    model_config = SettingsConfigDict(env_prefix="fastid_legal_", extra="ignore")


legal_settings = LegalSettings()
