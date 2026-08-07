"""Tests for optional speech-to-text adapters."""

from __future__ import annotations

import importlib
from types import SimpleNamespace

from cybercolleague.voice.stt import FasterWhisperSTT, NullSTT, OpenAIWhisperSTT, default_stt


def test_null_stt_returns_empty():
    """Test offline STT returns no transcript."""
    assert NullSTT().transcribe("audio.wav") == ""


def test_default_stt_returns_null_when_faster_whisper_missing(monkeypatch):
    """Test missing faster-whisper does not break imports or factory calls."""
    monkeypatch.setattr(
        "cybercolleague.voice.stt.get_settings",
        lambda: SimpleNamespace(asr_provider="local", whisper_model="base"),
    )
    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None):
        if name == "faster_whisper":
            raise ModuleNotFoundError(name)
        return real_import_module(name, package)

    monkeypatch.setattr("cybercolleague.voice.stt.importlib.import_module", fake_import_module)

    assert isinstance(default_stt(), NullSTT)


def test_default_stt_returns_openai_provider(monkeypatch):
    """Test the factory selects OpenAI-compatible cloud ASR."""
    monkeypatch.setattr(
        "cybercolleague.voice.stt.get_settings",
        lambda: SimpleNamespace(
            asr_provider="openai",
            asr_api_key="test-key",
            asr_base_url="https://example.test/v1",
            asr_model="whisper-1",
        ),
    )

    assert isinstance(default_stt(), OpenAIWhisperSTT)


def test_default_stt_returns_null_for_none_provider(monkeypatch):
    """Test ASR can be disabled explicitly."""
    monkeypatch.setattr(
        "cybercolleague.voice.stt.get_settings",
        lambda: SimpleNamespace(asr_provider="none"),
    )

    assert isinstance(default_stt(), NullSTT)


def test_default_stt_returns_local_provider_when_available(monkeypatch):
    """Test the factory selects faster-whisper for local ASR when importable."""
    monkeypatch.setattr(
        "cybercolleague.voice.stt.get_settings",
        lambda: SimpleNamespace(asr_provider="local", whisper_model="tiny"),
    )
    real_import_module = importlib.import_module

    class FakeFasterWhisper:
        class WhisperModel:
            pass

    def fake_import_module(name: str, package: str | None = None):
        if name == "faster_whisper":
            return FakeFasterWhisper
        return real_import_module(name, package)

    monkeypatch.setattr("cybercolleague.voice.stt.importlib.import_module", fake_import_module)

    assert isinstance(default_stt(), FasterWhisperSTT)


def test_openai_whisper_returns_empty_without_key(monkeypatch):
    """Test missing cloud ASR key returns an empty transcript without raising."""
    monkeypatch.setattr(
        "cybercolleague.voice.stt.get_settings",
        lambda: SimpleNamespace(asr_api_key="", asr_base_url="", asr_model=""),
    )

    def fail_urlopen(*args, **kwargs):
        raise AssertionError("urlopen should not be called without a key")

    monkeypatch.setattr("cybercolleague.voice.stt.request.urlopen", fail_urlopen)

    assert OpenAIWhisperSTT().transcribe("audio.wav") == ""


def test_openai_whisper_returns_empty_on_request_failure(monkeypatch, tmp_path):
    """Test cloud ASR request failures return an empty transcript."""
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"fake wav")
    monkeypatch.setattr(
        "cybercolleague.voice.stt.get_settings",
        lambda: SimpleNamespace(
            asr_api_key="test-key",
            asr_base_url="https://example.test/v1",
            asr_model="whisper-1",
        ),
    )

    def fail_urlopen(*args, **kwargs):
        raise OSError("network unavailable")

    monkeypatch.setattr("cybercolleague.voice.stt.request.urlopen", fail_urlopen)

    assert OpenAIWhisperSTT().transcribe(str(audio)) == ""


def test_faster_whisper_transcribe_auto_detects_chinese_and_english(monkeypatch):
    """Test faster-whisper keeps bilingual project vocabulary without forcing one language."""
    calls = []

    class Segment:
        text = " 你好 "

    class FakeModel:
        def __init__(self, model_name: str, **kwargs) -> None:
            self.model_name = model_name
            self.options = kwargs

        def transcribe(self, audio_path: str, **kwargs):
            calls.append((audio_path, kwargs))
            return [Segment()], object()

    class FakeFasterWhisper:
        WhisperModel = FakeModel

    def fake_import_module(name: str, package: str | None = None):
        if name == "faster_whisper":
            return FakeFasterWhisper
        return importlib.import_module(name, package)

    monkeypatch.setattr("cybercolleague.voice.stt.importlib.import_module", fake_import_module)

    transcript = FasterWhisperSTT(model_name="tiny").transcribe("audio.wav")

    assert transcript == "你好"
    assert FasterWhisperSTT(model_name="tiny").model_name == "tiny"
    assert calls == [
        (
            "audio.wav",
            {
                "beam_size": 5,
                "vad_filter": True,
                "vad_parameters": {
                    "threshold": 0.3,
                    "min_speech_duration_ms": 100,
                    "min_silence_duration_ms": 500,
                    "speech_pad_ms": 200,
                },
                "condition_on_previous_text": False,
                "temperature": 0,
                "no_speech_threshold": 0.6,
                "log_prob_threshold": -1.0,
                "initial_prompt": (
                    "The user is describing a project in Chinese or English, including papers, code, "
                    "datasets, baselines, coursework, and experimental results. "
                    "以下是用户用中文或英文介绍电脑上的项目、论文、代码、数据集、baseline、课程作业和实验结果。"
                ),
            },
        )
    ]


def test_faster_whisper_rejects_common_silence_hallucinations(monkeypatch):
    """Silent rolling chunks must not become fake project speech."""

    class Segment:
        text = "请不吝点赞，转发，转发，转发"

    class FakeModel:
        def __init__(self, _model_name: str, **_kwargs) -> None:
            pass

        def transcribe(self, _audio_path: str, **_kwargs):
            return [Segment()], object()

    monkeypatch.setattr(
        "cybercolleague.voice.stt.importlib.import_module",
        lambda _name: type("FakeFasterWhisper", (), {"WhisperModel": FakeModel}),
    )

    assert FasterWhisperSTT(model_name="tiny").transcribe("silent.webm") == ""


def test_faster_whisper_prefers_the_bundled_desktop_model(monkeypatch, tmp_path):
    """The packaged app must use its offline model instead of fetching one."""
    bundled_model = tmp_path / "faster-whisper-small"
    monkeypatch.setenv("CYBERCOLLEAGUE_WHISPER_MODEL", str(bundled_model))
    monkeypatch.setattr(
        "cybercolleague.voice.stt.get_settings",
        lambda: SimpleNamespace(whisper_model="tiny"),
    )

    assert FasterWhisperSTT().model_name == str(bundled_model)


def test_faster_whisper_uses_cached_model_before_network(monkeypatch):
    """A complete local model must not depend on a Hugging Face metadata request."""
    constructor_calls = []

    class FakeModel:
        def __init__(self, model_name: str, **kwargs) -> None:
            constructor_calls.append((model_name, kwargs))

    class FakeFasterWhisper:
        WhisperModel = FakeModel

    monkeypatch.setattr(
        "cybercolleague.voice.stt.importlib.import_module",
        lambda _name: FakeFasterWhisper,
    )

    FasterWhisperSTT(model_name="small")._load_model()

    assert constructor_calls == [
        (
            "small",
            {"device": "cpu", "compute_type": "int8", "local_files_only": True},
        )
    ]


def test_faster_whisper_downloads_only_when_cache_is_missing(monkeypatch):
    """A first install may fall back to downloading the configured model once."""
    constructor_calls = []

    class FakeModel:
        def __init__(self, model_name: str, **kwargs) -> None:
            constructor_calls.append((model_name, kwargs))
            if kwargs.get("local_files_only"):
                raise OSError("model is not cached")

    class FakeFasterWhisper:
        WhisperModel = FakeModel

    monkeypatch.setattr(
        "cybercolleague.voice.stt.importlib.import_module",
        lambda _name: FakeFasterWhisper,
    )

    FasterWhisperSTT(model_name="small")._load_model()

    assert constructor_calls == [
        (
            "small",
            {"device": "cpu", "compute_type": "int8", "local_files_only": True},
        ),
        ("small", {"device": "cpu", "compute_type": "int8"}),
    ]
