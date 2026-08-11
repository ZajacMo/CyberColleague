"""Tests for lightweight text chat adapters."""

from __future__ import annotations

import base64
import json
from urllib.error import URLError

from cybercolleague.agent.chat import (
    ChatMessage,
    ChatModel,
    KimiChatModel,
    NullChatModel,
    OpenAICompatibleChatModel,
    default_chat_model,
)


def test_null_chat_model_returns_empty():
    """Test offline chat returns no content."""
    assert NullChatModel().reply([ChatMessage(role="user", content="hello")]) == ""


def test_chat_model_stream_falls_back_to_reply():
    """Test base stream support yields the complete reply."""

    class FixedChat(ChatModel):
        def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
            return "complete"

    assert list(FixedChat().reply_stream([ChatMessage(role="user", content="hi")])) == ["complete"]


def test_default_chat_model_uses_null_without_key(monkeypatch):
    """Test default chat gracefully disables network chat without credentials."""
    monkeypatch.setenv("LLM_PROVIDER", "kimi")
    monkeypatch.setattr("cybercolleague.agent.chat._settings_llm_config", lambda: ("", "", ""))
    monkeypatch.delenv("KIMI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    assert isinstance(default_chat_model(), NullChatModel)


def test_default_chat_model_uses_kimi_with_key(monkeypatch):
    """Test Kimi credentials enable the Messages-compatible chat model."""
    monkeypatch.setenv("LLM_PROVIDER", "kimi")
    monkeypatch.setattr("cybercolleague.agent.chat._settings_llm_config", lambda: ("", "", ""))
    monkeypatch.setenv("KIMI_API_KEY", "test-key")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    model = default_chat_model()

    assert isinstance(model, KimiChatModel)
    assert model.api_key == "test-key"
    assert model.timeout == 5.0


def test_default_chat_model_can_reuse_groq_credentials(monkeypatch):
    """Working Groq credentials can power silent intake understanding too."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_OPENAI_API_KEY", "groq-test-key")
    monkeypatch.setenv("LLM_OPENAI_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("LLM_OPENAI_MODEL", "qwen/test")

    model = default_chat_model()

    assert isinstance(model, OpenAICompatibleChatModel)
    assert model.api_key == "groq-test-key"
    assert model.model == "qwen/test"


def test_default_chat_model_can_be_forced_offline(monkeypatch):
    """Bridge integration tests can exercise deterministic fallbacks without network calls."""
    monkeypatch.setenv("CYBERCOLLEAGUE_DISABLE_LLM", "true")
    monkeypatch.setenv("LLM_OPENAI_API_KEY", "must-not-be-used")
    monkeypatch.setenv("LLM_OPENAI_BASE_URL", "https://example.invalid")

    assert isinstance(default_chat_model(), NullChatModel)


def test_openai_compatible_chat_payload_keeps_spoken_text(monkeypatch):
    captured: dict[str, object] = {}
    image_bytes = b"\x89PNG\r\n\x1a\nvisual-payload"

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self) -> bytes:
            return b'{"choices":[{"message":{"content":"understood"}}]}'

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["headers"] = dict(request.header_items())
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    model = OpenAICompatibleChatModel(
        api_key="test-key",
        base_url="https://api.groq.com/openai/v1",
        model="qwen/test",
    )

    reply = model.reply(
        [ChatMessage(role="user", content="做一个 Python demo", image_bytes=image_bytes)],
        system="Return JSON",
    )

    assert reply == "understood"
    assert captured["payload"]["reasoning_format"] == "hidden"
    assert captured["payload"]["messages"] == [
        {"role": "system", "content": "Return JSON"},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "做一个 Python demo"},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": (
                            "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
                        )
                    },
                },
            ],
        },
    ]
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert "test-key" not in json.dumps(captured["payload"], ensure_ascii=False)


def test_openai_compatible_chat_payload_keeps_plain_text_compatible(monkeypatch):
    """Text-only messages retain the widely supported string content shape."""
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self) -> bytes:
            return b'{"choices":[{"message":{"content":"ok"}}]}'

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    model = OpenAICompatibleChatModel(
        api_key="secret-not-for-payload",
        base_url="https://example.invalid/v1",
        model="vision-test",
    )

    assert model.reply([ChatMessage(role="user", content="  hello  ")]) == "ok"
    assert captured["payload"]["messages"] == [{"role": "user", "content": "hello"}]
    assert "reasoning_format" not in captured["payload"]
    assert "secret-not-for-payload" not in json.dumps(captured["payload"])


def test_openai_compatible_chat_detects_jpeg_image_payload(monkeypatch):
    """JPEG screenshots are labelled from their bytes instead of assumed to be PNG."""
    captured: dict[str, object] = {}
    image_bytes = b"\xff\xd8\xff\xe0jpeg-payload"

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self) -> bytes:
            return b'{"choices":[{"message":{"content":"seen"}}]}'

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    model = OpenAICompatibleChatModel(
        api_key="test-key",
        base_url="https://example.invalid/v1",
        model="vision-test",
    )

    assert (
        model.reply([ChatMessage(role="user", content="看图", image_bytes=image_bytes)]) == "seen"
    )
    image_url = captured["payload"]["messages"][0]["content"][1]["image_url"]["url"]
    assert image_url == "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode("ascii")


def test_openai_compatible_chat_omits_unsupported_or_oversized_images(monkeypatch):
    """Unsafe image bytes degrade to text without expanding the request payload."""
    captured_payloads: list[dict[str, object]] = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self) -> bytes:
            return b'{"choices":[{"message":{"content":"ok"}}]}'

    def fake_urlopen(request, timeout):
        captured_payloads.append(json.loads(request.data.decode("utf-8")))
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    monkeypatch.setattr("cybercolleague.agent.chat._MAX_OPENAI_IMAGE_BYTES", 12)
    model = OpenAICompatibleChatModel(
        api_key="test-key",
        base_url="https://example.invalid/v1",
        model="vision-test",
    )

    assert model.reply([ChatMessage("user", "unknown", image_bytes=b"not-an-image")]) == "ok"
    assert (
        model.reply([ChatMessage("user", "too large", image_bytes=b"\x89PNG\r\n\x1a\n12345")])
        == "ok"
    )

    assert [payload["messages"] for payload in captured_payloads] == [
        [{"role": "user", "content": "unknown"}],
        [{"role": "user", "content": "too large"}],
    ]


def test_kimi_chat_failure_opens_short_circuit(monkeypatch):
    """Test one network failure avoids repeated blocking calls during fallback."""
    calls = 0

    def failing_urlopen(_request, timeout):
        nonlocal calls
        calls += 1
        raise URLError("offline")

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", failing_urlopen)
    model = KimiChatModel(
        api_key="test-key",
        timeout=0.1,
        failure_cooldown_seconds=30.0,
    )

    assert model.reply([ChatMessage(role="user", content="first")]) == ""
    assert model.reply([ChatMessage(role="user", content="second")]) == ""
    assert calls == 1


def test_kimi_chat_payload_is_text_messages(monkeypatch):
    """Test Kimi chat sends Anthropic Messages text payloads without real network."""
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self) -> bytes:
            return b'{"content":[{"type":"text","text":"hi back"}]}'

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["headers"] = dict(request.header_items())
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    model = KimiChatModel(
        api_key="test-key",
        base_url="https://api.kimi.com/coding",
        model="kimi-test",
        timeout=1.5,
    )

    reply = model.reply(
        [ChatMessage(role="user", content="hello")],
        system="be brief",
    )
    payload = captured["payload"]

    assert reply == "hi back"
    assert captured["url"] == "https://api.kimi.com/coding/v1/messages"
    assert captured["timeout"] == 1.5
    assert payload["model"] == "kimi-test"
    assert payload["system"] == "be brief"
    assert payload["messages"] == [{"role": "user", "content": "hello"}]
    assert "modalities" not in payload
    assert captured["headers"]["X-api-key"] == "test-key"
    assert captured["headers"]["Anthropic-version"] == "2023-06-01"


def test_kimi_chat_payload_supports_multimodal_messages(monkeypatch):
    """Test image messages use content blocks and Kimi modalities."""
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self) -> bytes:
            return b'{"content":[{"type":"text","text":"seen"}]}'

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    model = KimiChatModel(api_key="test-key", model="kimi-test")

    reply = model.reply(
        [
            ChatMessage(role="user", content="hello"),
            ChatMessage(role="user", content="look", image_bytes=b"png-bytes"),
        ]
    )
    payload = captured["payload"]

    assert reply == "seen"
    assert payload["modalities"] == {"input": ["text", "image"], "output": ["text"]}
    assert payload["messages"][0] == {"role": "user", "content": "hello"}
    assert payload["messages"][1]["role"] == "user"
    assert payload["messages"][1]["content"] == [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.b64encode(b"png-bytes").decode("ascii"),
            },
        },
        {"type": "text", "text": "look"},
    ]


def test_kimi_chat_stream_yields_sse_text_chunks(monkeypatch):
    """Test Kimi streaming parses Anthropic SSE deltas without real network."""
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def __iter__(self):
            lines = [
                "event: message_start\n",
                "\n",
                'data: {"type":"message_start"}\n',
                'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"你"}}\n',
                "data: not-json\n",
                'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"好"}}\n',
                "data: [DONE]\n",
            ]
            return iter(line.encode("utf-8") for line in lines)

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)
    model = KimiChatModel(api_key="test-key", model="kimi-test", timeout=1.5)

    chunks = list(model.reply_stream([ChatMessage(role="user", content="hello")]))

    assert chunks == ["你", "好"]
    assert "".join(chunks) == "你好"
    assert captured["payload"]["stream"] is True
    assert captured["timeout"] == 1.5


def test_kimi_chat_stream_without_key_yields_nothing(monkeypatch):
    """Test missing credentials do not raise or produce chunks."""

    def fake_urlopen(_request, _timeout):
        raise AssertionError("network should not be called")

    monkeypatch.setattr("cybercolleague.agent.chat.urlopen", fake_urlopen)

    assert list(KimiChatModel(api_key="").reply_stream([ChatMessage("user", "hi")])) == []
