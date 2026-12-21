"""Configuration management for CyberColleague."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM (Kimi API)
    llm_api_key: str = Field(default="", alias="KIMI_API_KEY")
    llm_base_url: str = Field(default="https://api.kimi.com/coding")
    llm_model: str = Field(default="kimi-for-coding")
    llm_provider: str = Field(default="kimi", alias="LLM_PROVIDER")
    llm_openai_api_key: str = Field(default="", alias="LLM_OPENAI_API_KEY")
    llm_openai_base_url: str = Field(default="", alias="LLM_OPENAI_BASE_URL")
    llm_openai_model: str = Field(default="qwen/qwen3.6-27b", alias="LLM_OPENAI_MODEL")

    # ASR provider (openai=Groq/OpenAI, none=disabled)
    asr_provider: str = Field(default="openai", alias="ASR_PROVIDER")
    asr_api_key: str = Field(default="", alias="ASR_API_KEY")
    asr_base_url: str = Field(default="", alias="ASR_BASE_URL")
    asr_model: str = Field(default="", alias="ASR_MODEL")

    # Voice capture
    vad_threshold: float = Field(default=0.5)
    vad_stop_secs: float = Field(default=0.8)
    sample_rate: int = Field(default=16000)

    @property
    def data_dir(self) -> Path:
        path = Path("./data")
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    env_file = os.environ.get("CYBERCOLLEAGUE_ENV_FILE", ".env").strip() or ".env"
    return Settings(_env_file=env_file)


def reload_settings(env_file: str | None = None) -> Settings:
    """Reload settings from disk without restarting the bridge process."""
    if env_file is not None and env_file.strip():
        os.environ["CYBERCOLLEAGUE_ENV_FILE"] = env_file.strip()
    get_settings.cache_clear()
    return get_settings()
