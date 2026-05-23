# CyberColleague 技术架构 v2

## 核心设计理念

CyberColleague 不是"会议录音工具"，也不是"代码编辑器"。
它是一个**以会议场景为核心的通用 AI Agent 框架**，像 OpenClaw/Hermes Agent 一样：
- 通过**工具调用**完成任意任务
- 通过**插件系统**扩展能力
- 通过**网关抽象**对接多平台
- 通过**状态管理**保持上下文

## 1. 整体架构

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         CyberColleague 架构 v2                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                        Plugin System (插件层)                        │   │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐  │   │
│  │  │ Meeting  │ │  Notify  │ │  Memory  │ │  Vision  │ │  Tool    │  │   │
│  │  │ (会议接入)│ │ (消息通知)│ │ (记忆系统)│ │ (视觉理解)│ │ (工具集) │  │   │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────────┘  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                    │                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                      Core Engine (核心引擎)                          │   │
│  │                                                                     │   │
│  │  ┌─────────────┐    ┌─────────────┐    ┌─────────────────────────┐ │   │
│  │  │   Agent     │◀──▶│   Tool      │◀──▶│   Environment           │ │   │
│  │  │   Loop      │    │   Registry  │    │   Manager               │ │   │
│  │  │             │    │             │    │   (local/docker/remote) │ │   │
│  │  └──────┬──────┘    └─────────────┘    └─────────────────────────┘ │   │
│  │         │                                                           │   │
│  │  ┌──────┴──────┐    ┌─────────────┐    ┌─────────────────────────┐ │   │
│  │  │   State     │◀──▶│   Session   │◀──▶│   Gateway               │ │   │
│  │  │   Manager   │    │   Store     │    │   (多平台抽象)           │ │   │
│  │  │             │    │  (SQLite)   │    │                         │ │   │
│  │  └─────────────┘    └─────────────┘    └─────────────────────────┘ │   │
│  │                                                                     │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                    │                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                      Transport Layer (传输层)                        │   │
│  │                                                                     │   │
│  │  ┌─────────────┐    ┌─────────────┐    ┌─────────────────────────┐ │   │
│  │  │   Voice     │    │   Screen    │    │   WebSocket             │ │   │
│  │  │   Pipeline  │    │   Capture   │    │   Server                │ │   │
│  │  │  (VAD/STT/  │    │  (视觉输入)  │    │  (控制接口)             │ │   │
│  │  │   TTS)      │    │             │    │                         │ │   │
│  │  └─────────────┘    └─────────────┘    └─────────────────────────┘ │   │
│  │                                                                     │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 2. 核心引擎设计

### 2.1 Agent Loop (智能体循环)

学习 Hermes Agent 的 `run_conversation()` 模式：

```python
class CyberColleagueAgent:
    """
    核心智能体循环：接收输入 → 思考 → 调用工具 → 观察结果 → 回复
    """
    
    def run(self, context: MeetingContext) -> AgentResponse:
        messages = self._build_messages(context)
        
        for iteration in range(self.max_iterations):
            # 1. LLM 思考
            response = self.llm.chat(messages=messages, tools=self.tool_registry.get_schemas())
            
            # 2. 检查是否需要工具调用
            if response.tool_calls:
                for tool_call in response.tool_calls:
                    # 3. 执行工具
                    result = self.tool_registry.execute(
                        name=tool_call.name,
                        args=tool_call.args,
                        environment=self.env_manager.get_env()  # 在指定环境中执行
                    )
                    # 4. 观察结果
                    messages.append({"role": "tool", "content": result})
            else:
                # 5. 直接回复
                return AgentResponse(text=response.content, actions=self._extract_actions(response))
```

### 2.2 Tool Registry (工具注册表)

学习 OpenClaw 的 Plugin SDK：

```python
# tools/registry.py
class ToolRegistry:
    """工具注册表：自动发现并管理所有可用工具"""
    
    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._discover_tools()
    
    def _discover_tools(self):
        """自动发现 tools/ 目录下的所有工具"""
        for module in importlib.import_module('tools').__path__:
            for file in Path(module).glob('*.py'):
                if file.name.startswith('_'): continue
                self._register_from_module(file.stem)
    
    def register(self, tool: Tool):
        """注册工具（插件调用）"""
        self._tools[tool.name] = tool
    
    def execute(self, name: str, args: dict, environment: Environment = None) -> ToolResult:
        """在指定环境中执行工具"""
        tool = self._tools[name]
        if environment:
            return environment.execute(tool, args)
        return tool.run(**args)
```

### 2.3 Environment Manager (环境管理器)

学习 Hermes Agent 的 environments/：

```python
# environments/manager.py
class EnvironmentManager:
    """
    管理任务执行环境：本地、Docker、远程 SSH
    让工具在不同环境中安全执行
    """
    
    def get_env(self, env_type: str = "local") -> Environment:
        env_map = {
            "local": LocalEnvironment(),
            "docker": DockerEnvironment(image="cybercolleague-sandbox"),
            "ssh": SSHEnvironment(host=self.config.remote_host),
        }
        return env_map.get(env_type, env_map["local"])

class LocalEnvironment(Environment):
    """本地执行：直接调用"""
    def execute(self, tool: Tool, args: dict) -> ToolResult:
        return tool.run(**args)

class DockerEnvironment(Environment):
    """Docker 执行：隔离沙箱"""
    def execute(self, tool: Tool, args: dict) -> ToolResult:
        container = self._get_or_create_container()
        return container.run(tool, args)
```

## 3. 插件系统

### 3.1 插件接口

```python
# plugins/base.py
class Plugin(ABC):
    """所有插件的基类"""
    
    @property
    @abstractmethod
    def name(self) -> str: ...
    
    @property
    def version(self) -> str: return "1.0.0"
    
    @abstractmethod
    def initialize(self, context: PluginContext): ...
    
    @abstractmethod
    def shutdown(self): ...

class MeetingPlugin(Plugin):
    """会议接入插件接口"""
    @abstractmethod
    async def join(self, meeting_url: str) -> MeetingConnection: ...
    @abstractmethod
    async def leave(self): ...
    @abstractmethod
    def on_audio_frame(self, callback: Callable[[AudioFrame], None]): ...

class NotifyPlugin(Plugin):
    """通知插件接口"""
    @abstractmethod
    async def send(self, message: str, target: str): ...
    @abstractmethod
    async def receive(self) -> AsyncIterator[Message]: ...
```

### 3.2 内置插件

| 插件 | 类型 | 功能 | 开源依赖 |
|------|------|------|----------|
| **zoom_meeting** | Meeting | Zoom 会议接入 | MeetingBaas SDK |
| **teams_meeting** | Meeting | Teams 会议接入 | MeetingBaas SDK |
| **slack_notify** | Notify | Slack 消息 | slack-bolt |
| **wechat_notify** | Notify | 微信消息 | wechaty |
| **discord_notify** | Notify | Discord 消息 | discord.py |
| **mem0_memory** | Memory | 长期记忆 | mem0 |
| **chroma_memory** | Memory | 向量检索 | chromadb |
| **file_tool** | Tool | 文件操作 | 内置 |
| **shell_tool** | Tool | Shell 执行 | 内置 |
| **browser_tool** | Tool | 浏览器自动化 | playwright |
| **code_tool** | Tool | 代码编辑 | aider (可选) |

## 4. 状态与会话管理

### 4.1 会议状态机

```python
class MeetingStateMachine:
    """
    会议状态管理：
    IDLE → CONNECTING → JOINED → LISTENING → SPEAKING → LEAVING → IDLE
    """
    
    states = ["idle", "connecting", "joined", "listening", "speaking", "leaving"]
    
    def __init__(self):
        self.state = "idle"
        self.context = MeetingContext()  # 当前会议上下文
        self.participants = {}           # 参会者信息
        self.transcript = []             # 实时转录
        self.decisions = []              # 会议决策记录
```

### 4.2 会话持久化

```python
# state/store.py
class SessionStore:
    """
    SQLite + FTS5 会话存储
    学习 Hermes Agent 的 hermes_state.py
    """
    
    def save_meeting(self, meeting: MeetingRecord):
        """保存会议记录"""
        pass
    
    def search_meetings(self, query: str) -> List[MeetingRecord]:
        """FTS5 全文搜索历史会议"""
        pass
    
    def get_meeting_tasks(self, meeting_id: str) -> List[Task]:
        """获取会议产生的任务"""
        pass
```

## 5. 网关抽象 (Gateway)

学习 Hermes Agent 的 gateway/platforms/：

```python
# gateway/base.py
class Gateway(ABC):
    """
    网关抽象：统一的消息收发接口
    无论是会议聊天、Slack、微信，都通过网关交互
    """
    
    @abstractmethod
    async def send(self, message: Message): ...
    
    @abstractmethod
    async def receive(self) -> AsyncIterator[Message]: ...
    
    @abstractmethod
    def on_command(self, command: str, handler: Callable): ...

# 使用示例：
# 会议中发言 → gateway.send(Message(text="好的，我来处理", platform="zoom"))
# Slack 收到指令 → gateway.receive() → 解析为 Command → 执行
```

## 6. 工具集设计

### 6.1 内置工具

| 工具名 | 功能 | 示例调用 |
|--------|------|----------|
| `file_read` | 读取文件 | `{path: "/docs/spec.md"}` |
| `file_write` | 写入文件 | `{path: "/docs/notes.md", content: "..."}` |
| `shell_exec` | 执行命令 | `{command: "git log --oneline -5"}` |
| `browser_navigate` | 浏览器访问 | `{url: "https://jira.example.com/123"}` |
| `browser_screenshot` | 页面截图 | `{selector: "#issue-content"}` |
| `http_request` | HTTP 请求 | `{method: "GET", url: "..."}` |
| `memory_search` | 记忆检索 | `{query: "上次的决策"}` |
| `memory_save` | 保存记忆 | `{key: "决策", value: "..."}` |
| `task_create` | 创建任务 | `{title: "实现登录", assignee: "@user"}` |
| `notify_send` | 发送通知 | `{platform: "slack", message: "..."}` |

### 6.2 工具执行流程

```
用户语音: "把会议纪要整理一下发到 Slack"
    ↓
STT → LLM 理解意图
    ↓
LLM 决定调用工具链:
  1. memory_search({query: "当前会议纪要"})
     → 返回会议转录文本
  2. file_write({path: "/tmp/summary.md", content: "..."})
     → 生成整理后的文档
  3. notify_send({platform: "slack", channel: "#general", message: "..."})
     → 发送到 Slack
    ↓
LLM 生成语音回复: "已发送"
    ↓
TTS 播报
```

## 7. 与 OpenClaw/Hermes Agent 的对比

| 能力 | OpenClaw | Hermes Agent | CyberColleague |
|------|----------|--------------|----------------|
| **核心定位** | 通用 AI Agent | 通用 AI Agent | **会议场景 Agent** |
| **交互方式** | CLI / API | CLI / TUI / 多平台 | **语音 + 会议 + 消息** |
| **工具框架** | Plugin SDK | tools/registry.py | **相同模式** |
| **环境管理** | - | local/docker/ssh | **相同模式** |
| **多平台** | - | 20+ 平台 | **会议平台 + IM** |
| **语音能力** | - | TTS 可选 | **原生实时语音** |
| **视觉能力** | - | 截图可选 | **原生屏幕共享** |
| **记忆系统** | - | mem0/honcho | **相同模式** |
| **插件生态** | 130+ | 20+ | **目标：会议专用插件** |

## 8. 开发路线图

### Phase 1: 核心引擎
- [ ] Tool Registry + 自动发现
- [ ] Agent Loop (工具调用循环)
- [ ] Environment Manager (本地/Docker)
- [ ] Session Store (SQLite)

### Phase 2: 会议接入
- [ ] MeetingPlugin 接口
- [ ] Zoom/Teams/Meet 插件
- [ ] 语音 Pipeline 接入会议流

### Phase 3: 工具生态
- [ ] file/shell/browser 基础工具
- [ ] notify 插件 (Slack/微信/Discord)
- [ ] memory 插件 (mem0/chroma)

### Phase 4: 智能化
- [ ] 会议意图识别
- [ ] 自动任务提取
- [ ] 会后自动跟进

## 9. 关键开源依赖

| 用途 | 项目 | GitHub |
|------|------|--------|
| **语音 Pipeline** | Pipecat | [pipecat-ai/pipecat](https://github.com/pipecat-ai/pipecat) |
| **会议接入** | MeetingBaas | [Meeting-Baas/meeting-bot-sdk](https://github.com/Meeting-Baas/meeting-bot-sdk) |
| **工具框架参考** | Hermes Agent | [nousresearch/hermes-agent](https://github.com/nousresearch/hermes-agent) *(内部)* |
| **插件框架参考** | OpenClaw | [openclaw/openclaw](https://github.com/openclaw/openclaw) *(内部)* |
| **记忆系统** | Mem0 | [mem0ai/mem0](https://github.com/mem0ai/mem0) |
| **向量数据库** | ChromaDB | [chroma-core/chroma](https://github.com/chroma-core/chroma) |
| **代码编辑** *(可选)* | Aider | [Aider-AI/aider](https://github.com/Aider-AI/aider) |
| **浏览器自动化** | Playwright | [microsoft/playwright](https://github.com/microsoft/playwright) |

---

**核心洞察**: CyberColleague 不是"带语音的代码编辑器"，而是"**带会议能力的通用 Agent 框架**
