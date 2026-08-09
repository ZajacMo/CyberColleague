"""Tests for local configuration loading."""

from cybercolleague.config import get_settings


def test_settings_can_load_private_env_file(monkeypatch, tmp_path):
    """A packaged app can keep API credentials outside its signed bundle."""
    env_file = tmp_path / "runtime.env"
    env_file.write_text(
        "ASR_PROVIDER=openai\n"
        "ASR_MODEL=test-bilingual-model\n"
        "LLM_PROVIDER=groq\n"
        "LLM_OPENAI_MODEL=qwen/test\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("CYBERCOLLEAGUE_ENV_FILE", str(env_file))
    get_settings.cache_clear()

    try:
        settings = get_settings()
        assert settings.asr_provider == "openai"
        assert settings.asr_model == "test-bilingual-model"
        assert settings.llm_provider == "groq"
        assert settings.llm_openai_model == "qwen/test"
    finally:
        get_settings.cache_clear()
