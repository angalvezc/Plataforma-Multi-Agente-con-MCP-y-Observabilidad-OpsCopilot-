from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, SecretStr
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"


def _split_commas(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


# In .env: values separated by commas, instead of the JSON that pydantic-settings expects.
CommaSeparated = Annotated[list[str], NoDecode, BeforeValidator(_split_commas)]


class Settings(BaseSettings):
    """Application settings, read from environment variables and backend/.env."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    # Absolute path, so the database is the same whatever the working directory is.
    database_url: str = f"sqlite:///{(DATA_DIR / 'opscopilot.db').as_posix()}"

    docs_dir: Path = DATA_DIR / "docs"
    chroma_dir: Path = DATA_DIR / "chroma"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    llm_provider: Literal["gemini", "groq"] = "gemini"
    # Applies to each model separately. 15 is the free limit of gemini-3.5-flash-lite.
    llm_requests_per_minute: int = Field(default=15, ge=1)
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    # Google retires gemini-3.1-flash-lite on 2027-05-07.
    gemini_fallback_models: CommaSeparated = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_models: CommaSeparated = ["openai/gpt-oss-20b"]

    # Conversations and tickets waiting for approval.
    checkpoints_path: Path = DATA_DIR / "checkpoints.db"

    # Without it no traces are sent. A local Phoenix is at http://127.0.0.1:6006
    phoenix_endpoint: str | None = None

    # API. The origin is the Vite development server.
    cors_origins: CommaSeparated = ["http://localhost:5173", "http://127.0.0.1:5173"]
    allowed_hosts: CommaSeparated = ["localhost", "127.0.0.1"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
