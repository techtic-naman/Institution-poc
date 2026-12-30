import logging
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# Repo root .env, whatever the current working directory is.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
SQLITE_FALLBACK_URL = "sqlite:///./poc.db"


class Settings(BaseSettings):
    # Precedence: real environment variables > .env > defaults.
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    app_name: str = "Institutional 1031 PoC"
    app_env: Literal["local", "staging", "production"] = "local"
    database_url: str = ""
    cors_origins: list[str] = ["http://localhost:5173"]
    openai_api_key: str = ""
    llm_model: str = "gpt-6.2-sol"
    llm_reasoning_effort: Literal["low", "medium", "high"] = "low"
    # Answers normally take about 5 seconds. A stuck call is dropped and retried once.
    llm_timeout_seconds: float = 9
    llm_max_retries: int = 1
    # Shared password for the demo accounts, and the key that signs login sessions. Both must be set in .env.
    demo_password: str = ""
    session_secret: str = ""
    # Shows the shared password on the login screen. Anyone who can open the page can then log in.
    show_demo_password: bool = False
    session_hours: int = 12

    @model_validator(mode="after")
    def _check_database_url(self) -> "Settings":
        if self.app_env == "local":
            if not self.database_url:
                logger.warning(
                    "Running on SQLite. Set DATABASE_URL in .env to use your local Postgres, "
                    "then run make db-create."
                )
                self.database_url = SQLITE_FALLBACK_URL
        elif not self.database_url or self.database_url.startswith("sqlite"):
            raise ValueError(
                f"APP_ENV={self.app_env} requires DATABASE_URL to be set to a non-SQLite database."
            )
        return self


settings = Settings()
