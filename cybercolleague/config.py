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

    # Meeting
    meetingbaas_api_key: str = Field(default="")
    default_meeting_platform: str = Field(default="zoom")

    # Memory
    chroma_db_path: str = Field(default="./data/chroma")
    mem0_config_path: str = Field(default="./data/mem0.json")

    # Server
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    log_level: str = Field(default="INFO")
    cors_origins: list[str] = Field(default=["*"])

    # Hermes
    hermes_root: str = Field(default="/opt/hermes")

    @property
    def data_dir(self) -> Path:
        path = Path("./data")
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    env_file = os.environ.get("CYBERCOLLEAGUE_ENV_FILE", ".env").strip() or ".env"
    return Settings(_env_file=env_file)
