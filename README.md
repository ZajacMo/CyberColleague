# CyberColleague 🤖💼

基于 [Pipecat](https://github.com/pipecat-ai/pipecat) 的实时语音交互 + 屏幕共享 AI 助手。

## 架构

```
浏览器 (你的机器)                    Docker/Server
┌──────────────────┐          ┌─────────────────────────┐
│ 🖥️ 屏幕捕获       │──JPEG──▶│                         │
│ 🎤 麦克风采集      │──PCM───▶│  Silero VAD             │
│                   │         │  → Whisper STT           │
│ 🔊 音频播放        │◀─MP3───│  → LLM (+ 屏幕截图)      │
│                   │◀─text───│  → Edge TTS              │
└──────────────────┘          └─────────────────────────┘
```

## 快速开始

### 1. 配置
```bash
cp .env.example .env
# 编辑 .env，填入你的 LLM API key
# 推荐使用支持 vision 的模型 (GPT-4o, Qwen-VL, Gemini)
```

### 2. 启动服务
```bash
cd /workspace/projects/voice-screen-agent
uv run server.py
```

### 3. 打开浏览器
访问 `http://localhost:8765`，点击「连接」按钮：
- 自动请求麦克风和屏幕共享权限
- 开始对着麦克风说话，AI 会看到你的屏幕并回复
- 也可以在文字输入框中输入文字

## 功能

- **实时语音交互**: Silero VAD 自动检测说话开始/结束，无需按键
- **屏幕共享**: 浏览器捕获屏幕，每 2 秒发送一帧给 AI
- **多模态理解**: AI 同时理解你的语音内容和屏幕画面
- **中文支持**: 默认使用中文 TTS 语音 (XiaoxiaoNeural)
- **对话历史**: 保持上下文，支持连续对话

## 配置说明

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `LLM_API_KEY` | LLM API 密钥 | (必填) |
| `LLM_BASE_URL` | API 地址 | `https://api.openai.com/v1` |
| `LLM_MODEL` | 模型名 | `gpt-4o` |
| `WHISPER_MODEL` | Whisper 模型大小 | `base` |
| `TTS_VOICE` | TTS 语音 | `zh-CN-XiaoxiaoNeural` |
| `VAD_THRESHOLD` | 语音检测阈值 | `0.5` |
| `VAD_STOP_SECS` | 静音多久算说完 | `0.8` |

### LLM 兼容性

任何 OpenAI 兼容的 API 都可以使用：
- OpenAI GPT-4o (推荐，支持 vision)
- Qwen-VL (支持 vision)
- Gemini (支持 vision)
- 本地 Ollama + LLaVA (支持 vision)
- 不支持 vision 的模型也能用，只是看不到屏幕

## 项目结构

```
voice-screen-agent/
├── server.py          # 主服务 (FastAPI + Pipecat)
├── client/
│   └── index.html     # 浏览器客户端
├── .env.example       # 配置模板
├── pyproject.toml     # 依赖
└── README.md
```

## 依赖

- pipecat-ai (核心框架)
- faster-whisper (本地 STT)
- edge-tts (免费云端 TTS)
- fastapi + uvicorn (Web 服务)
- openai (LLM API 客户端)
