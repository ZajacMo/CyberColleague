"""
Voice + Screen Sharing Agent Server
基于 Pipecat 的实时语音交互 + 屏幕共享 AI 助手

架构:
  Browser --[WebSocket: audio PCM + screen JPEG]--> Server
  Server: Silero VAD → Whisper STT → LLM (with vision) → Edge TTS
  Server --[WebSocket: MP3 audio + text]--> Browser

启动:
  cp .env.example .env  # 填入你的 API key
  uv run server.py
"""

import asyncio
import io
import json
import base64
import os
import numpy as np
from typing import Optional
from dataclasses import dataclass

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from dotenv import load_dotenv

from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams, VADState

load_dotenv()  # load project .env
load_dotenv("/opt/data/.env", override=False)  # fallback for KIMI_API_KEY etc.

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────

@dataclass
class Config:
    llm_api_key: str = os.getenv("LLM_API_KEY") or os.getenv("KIMI_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.kimi.com/coding")
    llm_model: str = os.getenv("LLM_MODEL", "kimi-k2.6")
    whisper_model: str = os.getenv("WHISPER_MODEL", "base")
    sample_rate: int = 16000
    tts_voice: str = os.getenv("TTS_VOICE", "zh-CN-XiaoxiaoNeural")
    vad_threshold: float = float(os.getenv("VAD_THRESHOLD", "0.5"))
    vad_stop_secs: float = float(os.getenv("VAD_STOP_SECS", "0.8"))
    system_prompt: str = os.getenv("SYSTEM_PROMPT",
        "你是一个智能助手，可以看到用户的屏幕截图。"
        "请根据用户的语音输入和屏幕内容，提供有帮助的回复。"
        "保持回复简洁，适合语音播报。不要使用 markdown 格式。"
    )

cfg = Config()

# ──────────────────────────────────────────────
# Services (lazy init)
# ──────────────────────────────────────────────

_whisper_model = None

def get_whisper():
    global _whisper_model
    if _whisper_model is None:
        print(f"[STT] Loading faster-whisper model: {cfg.whisper_model} ...")
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel(cfg.whisper_model, device="cpu", compute_type="int8")
        print("[STT] Model loaded.")
    return _whisper_model

def create_vad():
    """Create a per-connection VAD analyzer."""
    vad = SileroVADAnalyzer(
        params=VADParams(
            confidence=cfg.vad_threshold,
            stop_secs=cfg.vad_stop_secs,
            start_secs=0.2,
            min_volume=0.6,
        )
    )
    vad.set_sample_rate(cfg.sample_rate)
    return vad

# ──────────────────────────────────────────────
# LLM (OpenAI-compatible, with vision support)
# ──────────────────────────────────────────────

async def llm_chat(user_text: str, screen_jpeg_b64: Optional[str] = None, history: list = None) -> str:
    """Call Kimi LLM via Anthropic protocol, with optional screen image."""
    from anthropic import AsyncAnthropic

    client = AsyncAnthropic(api_key=cfg.llm_api_key, base_url=cfg.llm_base_url)

    # Build messages (Anthropic format: system is separate param)
    messages = []
    if history:
        messages.extend(history)

    # Build user content with optional image
    user_content = []
    if screen_jpeg_b64:
        user_content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": screen_jpeg_b64,
            }
        })
    user_content.append({"type": "text", "text": user_text})
    messages.append({"role": "user", "content": user_content})

    resp = await client.messages.create(
        model=cfg.llm_model,
        system=cfg.system_prompt,
        messages=messages,
        max_tokens=1024,
        temperature=0.7,
    )
    return resp.content[0].text

# ──────────────────────────────────────────────
# TTS (edge-tts, returns MP3 bytes)
# ──────────────────────────────────────────────

async def tts_synthesize(text: str) -> bytes:
    import edge_tts
    communicate = edge_tts.Communicate(text, cfg.tts_voice)
    audio_chunks = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_chunks.append(chunk["data"])
    return b"".join(audio_chunks)

# ──────────────────────────────────────────────
# STT (faster-whisper, runs in thread)
# ──────────────────────────────────────────────

def transcribe(audio_pcm: bytes) -> str:
    model = get_whisper()
    audio_np = np.frombuffer(audio_pcm, dtype=np.int16).astype(np.float32) / 32768.0
    segments, info = model.transcribe(audio_np, language=None, beam_size=5)
    text = "".join(seg.text for seg in segments).strip()
    return text

# ──────────────────────────────────────────────
# WebSocket Handler
# ──────────────────────────────────────────────

# VAD buffer size: 512 samples × 2 bytes = 1024 bytes
VAD_CHUNK_BYTES = 1024

async def handle_connection(ws: WebSocket):
    await ws.accept()
    print("[WS] Client connected")

    vad = create_vad()
    loop = asyncio.get_event_loop()

    # Pre-load whisper in background
    loop.run_in_executor(None, get_whisper)

    # Per-connection state
    audio_buffer = bytearray()
    speech_buffer = bytearray()
    is_speaking = False
    silence_count = 0
    latest_screen_b64: Optional[str] = None
    history: list = []

    # Silence threshold: how many VAD chunks of silence to trigger end-of-speech
    silence_chunks_threshold = max(1, int(cfg.vad_stop_secs * cfg.sample_rate / 512))

    try:
        async for raw_msg in ws.iter_text():
            try:
                msg = json.loads(raw_msg)
            except json.JSONDecodeError:
                continue

            msg_type = msg.get("type")

            if msg_type == "screen":
                latest_screen_b64 = msg.get("data")
                continue

            if msg_type == "audio":
                audio_b64 = msg.get("data")
                if not audio_b64:
                    continue
                audio_bytes = base64.b64decode(audio_b64)
                audio_buffer.extend(audio_bytes)

                # Process VAD in 1024-byte (512-sample) chunks
                while len(audio_buffer) >= VAD_CHUNK_BYTES:
                    chunk = bytes(audio_buffer[:VAD_CHUNK_BYTES])
                    audio_buffer = audio_buffer[VAD_CHUNK_BYTES:]

                    state = await vad.analyze_audio(chunk)

                    if state == VADState.SPEAKING or state == VADState.STARTING:
                        if not is_speaking:
                            is_speaking = True
                            speech_buffer.clear()
                            silence_count = 0
                            print("[VAD] Speech started")
                        speech_buffer.extend(chunk)
                        silence_count = 0

                    elif is_speaking:
                        # Still in speech — append this chunk (might be brief pause)
                        speech_buffer.extend(chunk)
                        if state == VADState.STOPPING or state == VADState.QUIET:
                            silence_count += 1
                            if silence_count >= silence_chunks_threshold:
                                # End of speech
                                pcm_data = bytes(speech_buffer)
                                is_speaking = False
                                silence_count = 0
                                print(f"[VAD] Speech ended, {len(pcm_data)} bytes")

                                if len(pcm_data) > cfg.sample_rate * 2:  # > 1 second
                                    asyncio.create_task(
                                        _process_speech(ws, pcm_data, latest_screen_b64, history)
                                    )
                                speech_buffer.clear()

            elif msg_type == "text":
                text = msg.get("data", "").strip()
                if text:
                    asyncio.create_task(
                        _process_speech(ws, None, latest_screen_b64, history, text_override=text)
                    )

    except WebSocketDisconnect:
        print("[WS] Client disconnected")
    except Exception as e:
        print(f"[WS] Error: {e}")
        import traceback
        traceback.print_exc()


async def _process_speech(
    ws: WebSocket,
    audio_pcm: Optional[bytes],
    screen_b64: Optional[str],
    history: list,
    text_override: Optional[str] = None,
):
    """STT → LLM → TTS → send audio back."""
    loop = asyncio.get_event_loop()

    # 1. Transcribe
    if text_override:
        user_text = text_override
    else:
        await _ws_send(ws, "status", "transcribing")
        user_text = await loop.run_in_executor(None, transcribe, audio_pcm)

    if not user_text or len(user_text.strip()) < 2:
        return

    print(f"[STT] {user_text}")
    await _ws_send(ws, "transcript", user_text)

    # 2. LLM
    await _ws_send(ws, "status", "thinking")
    history.append({"role": "user", "content": user_text})

    try:
        reply = await llm_chat(user_text, screen_b64, history[:-1])
    except Exception as e:
        reply = f"抱歉，出错了: {e}"
        print(f"[LLM] Error: {e}")

    history.append({"role": "assistant", "content": reply})
    if len(history) > 20:
        history[:] = history[-12:]

    print(f"[LLM] {reply}")
    await _ws_send(ws, "response", reply)

    # 3. TTS
    await _ws_send(ws, "status", "speaking")
    try:
        mp3_bytes = await tts_synthesize(reply)
        await _ws_send(ws, "audio", base64.b64encode(mp3_bytes).decode())
    except Exception as e:
        print(f"[TTS] Error: {e}")

    await _ws_send(ws, "status", "idle")


async def _ws_send(ws: WebSocket, msg_type: str, data: str):
    """Send a JSON message over WebSocket."""
    try:
        await ws.send_text(json.dumps({"type": msg_type, "data": data}))
    except Exception:
        pass

# ──────────────────────────────────────────────
# FastAPI App
# ──────────────────────────────────────────────

app = FastAPI(title="Voice Screen Agent")

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await handle_connection(ws)

@app.get("/")
async def index():
    return FileResponse("client/index.html")

app.mount("/static", StaticFiles(directory="client"), name="static")

@app.get("/health")
async def health():
    return {"status": "ok", "model": cfg.llm_model, "whisper": cfg.whisper_model}

# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8765"))

    print(f"""
╔══════════════════════════════════════════════╗
║  Voice + Screen Agent Server                ║
║  http://{host}:{port}                        ║
║                                              ║
║  LLM:     {cfg.llm_model:<33s}║
║  Whisper: {cfg.whisper_model:<33s}║
║  TTS:     {cfg.tts_voice:<33s}║
╚══════════════════════════════════════════════╝
""")

    uvicorn.run(app, host=host, port=port, log_level="info", ssl_keyfile="key.pem", ssl_certfile="cert.pem")
