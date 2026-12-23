from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"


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
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"

    # Conversations and tickets waiting for approval.
    checkpoints_path: Path = DATA_DIR / "checkpoints.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
