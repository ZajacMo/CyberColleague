"""
Voice + Screen Agent Server - Pipecat SmallWebRTCTransport 版本

架构:
  Browser ←→ SmallWebRTCTransport (WebRTC P2P)
              ↓
         Pipecat Pipeline:
         [transport.input()] 
              → [STT: faster-whisper] 
              → [LLM: Kimi K2.6 with vision] 
              → [TTS: Kokoro]
              → [transport.output()]

启动:
  uv run server_webrtc.py
"""

import argparse
import asyncio
import os
from contextlib import asynccontextmanager
from typing import Dict

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from loguru import logger

from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.whisper.stt import WhisperSTTService
from pipecat.services.kokoro.tts import KokoroTTSService
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
from pipecat.transports.smallwebrtc.connection import IceServer, SmallWebRTCConnection

load_dotenv()
load_dotenv("/opt/data/.env", override=False)

app = FastAPI()

@app.get("/")
async def index():
    return FileResponse("client/index.html")

app.mount("/static", StaticFiles(directory="client"), name="static")
pcs_map: Dict[str, SmallWebRTCConnection] = {}

ice_servers = [
    IceServer(urls="stun:stun.l.google.com:19302"),
]

SYSTEM_INSTRUCTION = """你是一个智能助手，可以看到用户的屏幕内容。
请根据用户的语音输入和屏幕内容，提供有帮助的回复。
保持回复简洁，适合语音播报。不要使用 markdown 格式。"""


async def run_bot(webrtc_connection):
    """Run the Pipecat pipeline for a WebRTC connection."""
    
    # 1. Transport with VAD
    transport = SmallWebRTCTransport(
        webrtc_connection=webrtc_connection,
        params=TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            video_in_enabled=True,   # Enable screen/video input
            video_out_enabled=False,
            vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=0.3)),
        ),
    )

    # 2. STT (faster-whisper)
    stt = WhisperSTTService(
        model="base",
        device="cpu",
    )

    # 3. LLM (Kimi via OpenAI-compatible API)
    llm = OpenAILLMService(
        api_key=os.getenv("KIMI_API_KEY", ""),
        base_url="https://api.kimi.com/coding",
        model="kimi-k2.6",
    )

    # 4. TTS (Kokoro - local, low latency)
    tts = KokoroTTSService(
        voice_id="af_heart",
    )

    # 5. Context management
    context = LLMContext([
        {"role": "system", "content": SYSTEM_INSTRUCTION}
    ])
    context_aggregator = LLMContextAggregatorPair(context)

    # 6. Build pipeline
    pipeline = Pipeline([
        transport.input(),
        stt,
        context_aggregator.user(),
        llm,
        tts,
        transport.output(),
        context_aggregator.assistant(),
    ])

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            enable_metrics=True,
            enable_usage_metrics=True,
        ),
    )

    @transport.event_handler("on_first_participant_joined")
    async def on_first_participant_joined(transport, participant):
        print(f"Participant joined: {participant}")
        await transport.capture_participant_video(participant["id"])

    @transport.event_handler("on_participant_left")
    async def on_participant_left(transport, participant, reason):
        print(f"Participant left: {participant}")
        await task.cancel()

    runner = PipelineRunner(handle_sigint=False)
    await runner.run(task)


@app.post("/api/offer")
async def offer(request: dict, background_tasks: BackgroundTasks):
    """Handle WebRTC SDP offer from client."""
    pc_id = request.get("pc_id")

    if pc_id and pc_id in pcs_map:
        pipecat_connection = pcs_map[pc_id]
        logger.info(f"Reusing existing connection for pc_id: {pc_id}")
        await pipecat_connection.renegotiate(
            sdp=request["sdp"],
            type=request["type"],
            restart_pc=request.get("restart_pc", False),
        )
    else:
        pipecat_connection = SmallWebRTCConnection(ice_servers)
        await pipecat_connection.initialize(sdp=request["sdp"], type=request["type"])

        @pipecat_connection.event_handler("closed")
        async def handle_disconnected(webrtc_connection: SmallWebRTCConnection):
            logger.info(f"Discarding peer connection for pc_id: {webrtc_connection.pc_id}")
            pcs_map.pop(webrtc_connection.pc_id, None)

        background_tasks.add_task(run_bot, pipecat_connection)

    answer = pipecat_connection.get_answer()
    pcs_map[answer["pc_id"]] = pipecat_connection
    return answer


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    coros = [pc.disconnect() for pc in pcs_map.values()]
    await asyncio.gather(*coros)
    pcs_map.clear()


@app.get("/health")
async def health():
    return {"status": "ok", "model": "kimi-k2.6", "transport": "small-webrtc"}


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="Voice Screen Agent - WebRTC")
    parser.add_argument("--host", default="0.0.0.0", help="Host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=7860, help="Port (default: 7860)")
    args = parser.parse_args()

    print(f"""
╔══════════════════════════════════════════════╗
║  Voice + Screen Agent - WebRTC               ║
║  http://{args.host}:{args.port}                       ║
║                                              ║
║  LLM:     kimi-k2.6                         ║
║  STT:     faster-whisper base               ║
║  TTS:     Kokoro                            ║
║  Transport: SmallWebRTCTransport            ║
╚══════════════════════════════════════════════╝
""")

    uvicorn.run(app, host=args.host, port=args.port)
