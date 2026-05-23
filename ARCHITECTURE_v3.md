# CyberColleague 技术架构 v3 — 基于复用的设计

## 核心原则：不造轮子，只造插件

CyberColleague 不是独立的 Agent 框架，而是**基于 Hermes Agent 的会议场景扩展包**。

## 1. 架构定位

```
┌─────────────────────────────────────────────────────────────┐
│                    CyberColleague                           │
│              (会议场景插件包 + 语音增强)                      │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │ meeting-*   │  │ voice-      │  │ screen-capture      │ │
│  │ plugins     │  │ pipecat     │  │ plugin              │ │
│  │ (会议接入)   │  │ (语音Pipeline)│  │ (视觉输入)          │ │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘ │
│         │                │                    │            │
│         └────────────────┼────────────────────┘            │
│                          │                                 │
│  ┌───────────────────────┴───────────────────────────────┐ │
│  │              Hermes Agent (完全复用)                   │ │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────────┐ │ │
│  │  │ Agent   │ │ Tool    │ │ Gateway │ │ Session     │ │ │
│  │  │ Loop    │ │ Registry│ │ (20+平台)│ │ Store       │ │ │
│  │  └─────────┘ └─────────┘ └─────────┘ └─────────────┘ │ │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────────┐ │ │
│  │  │ Env     │ │ Memory  │ │ Kanban  │ │ Image Gen   │ │ │
│  │  │ Manager │ │ Plugins │ │ Board   │ │ ...         │ │ │
│  │  └─────────┘ └─────────┘ └─────────┘ └─────────────┘ │ │
│  └───────────────────────────────────────────────────────┘ │
│                          │                                  │
│  ┌───────────────────────┴───────────────────────────────┐ │
│  │              基础设施 (复用或集成)                      │ │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────────┐ │ │
│  │  │ Pipecat │ │MeetingBaas│ │ Mem0   │ │ ChromaDB    │ │ │
│  │  │(语音)   │ │(会议SDK) │ │(记忆)   │ │ (向量检索)   │ │ │
│  │  └─────────┘ └─────────┘ └─────────┘ └─────────────┘ │ │
│  └───────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

## 2. 复用清单

### 2.1 完全复用 Hermes Agent

| Hermes 组件 | 用途 | 我们的使用方式 |
|------------|------|---------------|
| `run_agent.py` | Agent Loop | 直接导入 `AIAgent` 类 |
| `model_tools.py` | 工具调用编排 | 复用 `handle_function_call()` |
| `tools/registry.py` | 工具自动发现 | 我们的工具放到 `tools/` 目录 |
| `tools/environments/` | 多环境执行 | 直接使用 Docker/SSH 环境 |
| `gateway/` | 多平台网关 | 复用 Slack/Discord/微信等平台适配器 |
| `hermes_state.py` | 会话存储 | 直接复用 SQLite + FTS5 |
| `plugins/` | 插件系统 | 我们的插件遵循相同接口 |

**使用方式：**
```python
# 不需要复制代码，直接导入
from run_agent import AIAgent
from model_tools import handle_function_call
from tools.environments import DockerEnvironment
from gateway.platforms.slack import SlackGateway
```

### 2.2 集成第三方开源

| 项目 | 集成方式 | 封装目标 |
|------|---------|---------|
| **Pipecat** | pip 依赖 | 封装为 Hermes 的语音输入/输出工具 |
| **MeetingBaas** | pip 依赖 | 封装为 Hermes 的会议接入插件 |
| **Mem0** | Hermes 已有插件 | 直接使用 `plugins/memory/mem0/` |
| **ChromaDB** | Hermes 已有插件 | 直接使用 `plugins/memory/chroma/` |
| **faster-whisper** | 已有依赖 | 继续使用 |
| **Edge TTS** | 已有依赖 | 继续使用 |

## 3. 自研部分（真正需要写的代码）

### 3.1 会议插件 (plugins/meeting/)

```python
# plugins/meeting/base.py
from hermes.plugins.base import Plugin  # 复用 Hermes 插件接口

class MeetingPlugin(Plugin):
    """会议接入插件基类"""
    
    async def join(self, meeting_url: str) -> MeetingConnection:
        """加入会议"""
        pass
    
    async def leave(self):
        """离开会议"""
        pass
    
    def get_audio_stream(self) -> AudioStream:
        """获取音频流（送入 Pipecat）"""
        pass

# plugins/meeting/zoom.py
from meetingbaas import MeetingBaasClient  # 第三方 SDK

class ZoomMeetingPlugin(MeetingPlugin):
    """Zoom 会议插件"""
    
    def __init__(self):
        self.client = MeetingBaasClient()
    
    async def join(self, meeting_url: str):
        # 调用 MeetingBaas SDK
        return await self.client.join_meeting(meeting_url)
```

### 3.2 语音桥接 (voice/)

```python
# voice/bridge.py
"""
将 Pipecat 的语音 Pipeline 桥接到 Hermes 的 Agent Loop
不需要重写 Pipecat，只需要适配接口
"""

from pipecat.pipeline.pipeline import Pipeline  # 复用 Pipecat
from run_agent import AIAgent  # 复用 Hermes

class VoiceAgentBridge:
    """
    桥接器：将语音输入转换为 Hermes Agent 的文本输入
    将 Agent 的文本输出转换为语音输出
    """
    
    def __init__(self, agent: AIAgent, pipeline: Pipeline):
        self.agent = agent  # Hermes Agent
        self.pipeline = pipeline  # Pipecat Pipeline
    
    async def on_speech_text(self, text: str, context: MeetingContext):
        """当 Pipecat 识别到语音时，送入 Hermes Agent"""
        # 构建会议上下文消息
        message = self._build_message(text, context)
        
        # 调用 Hermes Agent 处理
        response = await self.agent.run_conversation(
            user_message=message,
            system_message=self._meeting_system_prompt()
        )
        
        # 将回复送入 Pipecat TTS
        await self.pipeline.speak(response.final_response)
```

### 3.3 会议状态机 (meeting/state.py)

```python
"""
Hermes 没有会议概念，这是我们需要自研的核心逻辑
"""

class MeetingState:
    """会议状态管理"""
    
    def __init__(self):
        self.status = "idle"  # idle | joining | active | leaving
        self.participants = {}
        self.transcript = []  # 实时转录
        self.agenda = []      # 会议议程
        self.decisions = []   # 决策记录
        self.action_items = [] # 待办事项
    
    def on_utterance(self, speaker: str, text: str):
        """新的发言"""
        self.transcript.append({"speaker": speaker, "text": text, "time": now()})
        
        # 提取决策和待办
        if self._is_decision(text):
            self.decisions.append(text)
        if self._is_action_item(text):
            self.action_items.append(self._parse_action(text))
```

### 3.4 Web UI (ui/)

```python
"""
会议管理和监控界面
复用 Hermes 的 Web 框架（如果有），或独立 FastAPI 应用
"""

from fastapi import FastAPI
from hermes_state import SessionStore  # 复用 Hermes 的存储

app = FastAPI()

@app.get("/api/meetings")
async def list_meetings():
    """列出历史会议"""
    store = SessionStore()
    return store.search_meetings(query="")

@app.post("/api/meetings/{id}/join")
async def join_meeting(id: str):
    """加入会议"""
    meeting = MeetingStateMachine()
    await meeting.join()
    return {"status": "joined"}
```

## 4. 代码结构

```
CyberColleague/
├── README.md
├── pyproject.toml              # 依赖：hermes-agent, pipecat-ai, meetingbaas
├── .env
│
├── plugins/                     # ← 我们的插件（遵循 Hermes 插件规范）
│   ├── meeting/
│   │   ├── __init__.py
│   │   ├── base.py             # 会议插件接口
│   │   ├── zoom.py             # Zoom 实现
│   │   ├── teams.py            # Teams 实现
│   │   └── meet.py             # Google Meet 实现
│   │
│   ├── voice/
│   │   ├── __init__.py
│   │   ├── pipecat_bridge.py   # Pipecat ↔ Hermes 桥接
│   │   └── screen_input.py     # 屏幕截图作为视觉输入
│   │
│   └── meeting-memory/         # 会议专用记忆
│       ├── __init__.py
│       └── store.py            # 会议记录存储
│
├── meeting/                     # ← 核心会议逻辑（自研）
│   ├── __init__.py
│   ├── state.py                # 会议状态机
│   ├── context.py              # 会议上下文构建
│   ├── transcript.py           # 转录管理
│   └── action_extractor.py     # 决策/待办提取
│
├── voice/                       # ← 语音桥接（自研）
│   ├── __init__.py
│   ├── bridge.py               # Pipecat ↔ Hermes 桥接
│   ├── pipeline.py             # Pipecat Pipeline 配置
│   └── prompts.py              # 会议场景提示词
│
├── ui/                          # ← Web 控制面板（自研）
│   ├── main.py                 # FastAPI 应用
│   ├── static/
│   └── templates/
│
├── scripts/
│   └── setup.sh                # 安装脚本：pip install hermes-agent pipecat-ai
│
└── tests/
```

## 5. 依赖关系

```toml
# pyproject.toml
[dependencies]
# 核心框架（复用）
"hermes-agent" = { path = "../hermes-agent" }  # 或 git submodule

# 语音 Pipeline（复用）
"pipecat-ai" = "^0.0.x"
"pipecat-ai[silero]" = "^0.0.x"
"pipecat-ai[whisper]" = "^0.0.x"
"faster-whisper" = "^1.0"
"edge-tts" = "^6.1"

# 会议接入（复用 SDK）
"meetingbaas" = "^0.1"

# 其他（复用）
"fastapi" = "^0.100"
"uvicorn" = "^0.23"
```

## 6. 启动流程

```bash
# 1. 安装（自动安装 Hermes Agent 作为依赖）
pip install -e .

# 2. 配置 Hermes
hermes setup  # 复用 Hermes 的配置流程

# 3. 启动 CyberColleague（加载我们的插件）
cybercolleague --config cybercolleague.yaml

# cybercolleague.yaml
plugins:
  - meeting-zoom
  - meeting-teams
  - voice-pipecat
  - meeting-memory

meeting:
  default_platform: zoom
  auto_join: false
  
voice:
  stt_model: faster-whisper-base
  tts_voice: zh-CN-XiaoxiaoNeural
```

## 7. 与 Hermes Agent 的关系

| 层级 | Hermes Agent | CyberColleague |
|------|-------------|----------------|
| **Agent 核心** | ✅ 提供 | ❌ 不复写 |
| **工具框架** | ✅ 提供 | ❌ 不复写 |
| **网关/平台** | ✅ 提供 20+ | ❌ 不复写 |
| **记忆系统** | ✅ 提供插件 | ❌ 不复写 |
| **会议接入** | ❌ 没有 | ✅ 我们开发 |
| **语音 Pipeline** | ❌ 没有 | ✅ 集成 Pipecat |
| **会议状态机** | ❌ 没有 | ✅ 我们开发 |
| **会议提示词** | ❌ 没有 | ✅ 我们开发 |
| **Web UI** | ❌ 没有 | ✅ 我们开发 |

## 8. 关键设计决策

### 决策 1：不复写 Agent Loop
**原因**：Hermes 的 `run_conversation()` 已经很好，支持工具调用、预算控制、中断处理。
**做法**：复用 `AIAgent` 类，通过 `system_message` 注入会议上下文。

### 决策 2：不复写 Tool Registry
**原因**：Hermes 的 `tools/registry.py` 已经支持自动发现。
**做法**：我们的工具放到 `tools/` 目录，自动注册。

### 决策 3：不复写 Gateway
**原因**：Hermes 已经支持 Slack/Discord/微信/钉钉等。
**做法**：直接复用 `gateway/platforms/` 下的适配器。

### 决策 4：不复写 State Store
**原因**：Hermes 的 `hermes_state.py` 已经有 SQLite + FTS5。
**做法**：复用 `SessionStore`，添加会议相关表。

## 9. 真正需要投入的工作

| 工作项 | 工作量 | 说明 |
|--------|--------|------|
| **Meeting Plugin 接口** | 小 | 定义插件规范，封装 MeetingBaas |
| **Pipecat ↔ Hermes 桥接** | 中 | 将语音流接入 Agent Loop |
| **会议状态机** | 中 | 会议生命周期管理 |
| **会议提示词工程** | 中 | 让 LLM 理解会议场景 |
| **Web UI** | 大 | 会议管理界面 |
| **测试** | 中 | 会议场景测试 |

**估算**：80% 复用，20% 自研。
