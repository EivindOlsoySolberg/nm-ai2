from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class TripletexConfig(BaseSettings):
    """Configuration for the standalone Tripletex agent loaded from environment variables."""

    consumer_token: str = Field(default="", alias="TRIPLETEX_CONSUMER_TOKEN")
    employee_token: str = Field(default="", alias="TRIPLETEX_EMPLOYEE_TOKEN")
    base_url: str = Field(default="https://api.tripletex.io/v2", alias="TRIPLETEX_BASE_URL")
    expiration_date: str = Field(default="2099-12-31", alias="TRIPLETEX_SESSION_EXPIRY")
    timeout_seconds: float = Field(default=20.0, alias="TRIPLETEX_TIMEOUT_SECONDS")
    max_retries: int = Field(default=2, alias="TRIPLETEX_MAX_RETRIES")
    verify_tls: bool = Field(default=True, alias="TRIPLETEX_VERIFY_TLS")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
