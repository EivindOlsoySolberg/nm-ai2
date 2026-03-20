from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    api_key: Optional[str] = Field(default=None, alias="TRIPLETEX_AGENT_API_KEY")
    verify_tls: bool = Field(default=True, alias="TRIPLETEX_VERIFY_TLS")
    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    openai_base_url: str = Field(default="https://api.openai.com/v1", alias="OPENAI_BASE_URL")
    openai_model: str = Field(default="gpt-5.4", alias="OPENAI_MODEL")
    openai_timeout_seconds: float = Field(default=45.0, alias="OPENAI_TIMEOUT_SECONDS")
    tripletex_timeout_seconds: float = Field(default=20.0, alias="TRIPLETEX_TIMEOUT_SECONDS")
    tripletex_max_retries: int = Field(default=1, alias="TRIPLETEX_MAX_RETRIES")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
