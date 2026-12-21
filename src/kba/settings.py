"""Typed settings: config.env (non-secret), then .env (secrets); process environment variables win (D24)."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """All settings. Secrets are SecretStr: their repr and str are masked."""

    model_config = SettingsConfigDict(env_file=(ROOT / "config.env", ROOT / ".env"), extra="ignore")

    rhokp_url: str
    rhokp_solr_url: str
    small_llm_base_url: str = ""
    small_llm_api_key: SecretStr = SecretStr("")
    small_llm_model: str = "gpt-oss-20b"
    small_llm_reasoning: str = "low"
    judge_base_url: str = ""
    judge_api_key: SecretStr = SecretStr("")
    judge_model: str = ""
    judge_reasoning: str = "low"
    assistant_url: str = "http://localhost:8000"
    data_dir: Path = ROOT / "data"


@lru_cache
def get_settings() -> Settings:
    """The settings, loaded once per process."""
    return Settings()
