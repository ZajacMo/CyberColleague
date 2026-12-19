# CyberColleague（赛博同事）

[English](README.md) | 简体中文

CyberColleague 是一个开源桌面 AI 同事：在用户明确开启后读取所共享的整个屏幕、持续听取中英文说明，把零散语音与屏幕材料整理成同一个任务上下文，然后研究、执行、验证并交付结果。

它不是需要用户手动配置 Agent 的聊天壳。多 Agent、记忆、模型适配、工具调用与任务编排都在后台完成；用户只面对一个任务对话和一个“开始/结束信息摄取”入口。

## 当前能力

- macOS / Windows Electron 桌面应用与独立品牌外壳。
- 一键启动屏幕与麦克风摄取；不请求摄像头。
- VAD 分段、Groq/OpenAI-compatible Whisper 中英双语转写，并支持可选的豆包实时语音摄取。
- 屏幕快照、OCR、macOS/Windows 窗口语义感知、材料读取和多模态模型输入。
- 异步多路复用 Python JSON-RPC bridge（读写分离、按会话加锁）。
- 动态信息清单、准备度判断、少量阻塞问题和共享任务大脑。
- DeepSeek 等已配置模型通过内部 Agent 运行时执行工具任务。
- 工具执行硬边界门控、工具授权、验证、恢复和持久化会话。

阶段三使用 Claude Agent SDK 作为工具运行时，但模型由应用中的专用执行模型配置决定；例如 `deepseek:deepseek-v4-flash` 仍调用 DeepSeek 端点，并不等于调用 Anthropic Claude 模型。

## 仓库结构

```text
CyberColleague/
├── cybercolleague/          # 打包进桌面端的 Python 摄取/工作流 bridge
│   ├── agent/               # 模型适配与执行引导
│   ├── context/             # 屏幕、窗口语义、OCR、材料与证据事件
│   ├── memory/              # 项目记忆与压缩
│   ├── voice/               # 录音、VAD、STT
│   └── workflow/            # 摄取、澄清、研究、准备度与任务状态
├── stage3-app/              # Electron + React + TypeScript 正式桌面应用
│   ├── src/main/            # 主进程、执行器、硬权限门控、MCP、数据层
│   ├── src/renderer/        # 产品界面
│   ├── src/shared/          # IPC、schema 与共享类型
│   └── packages/            # 仍被正式应用引用的工作区包
├── scripts/                 # Python bridge 打包脚本
├── docs/                    # 当前架构、启动会流程与路线图
├── PRODUCT.md               # 产品原则
└── DESIGN.md                # 产品级设计约束
```

`data/`、`.env`、截图、任务记忆、测试材料与构建输出均是本地运行数据，不会进入 GitHub。

## 本地开发

### Python bridge

```bash
uv sync --extra dev --extra voice
uv run pytest
uv run ruff check cybercolleague scripts
uv run ruff format --check cybercolleague scripts
```

模型与语音配置见 [`.env.example`](.env.example)。桌面应用正常运行时，模型 Provider 主要由应用设置和本地数据库管理，而不是把密钥写进仓库。

### 桌面应用

```bash
cd stage3-app
corepack pnpm install --frozen-lockfile
corepack pnpm dev
```

完整质量检查：

```bash
corepack pnpm build:check
corepack pnpm build
```

打包当前平台：

```bash
corepack pnpm build:bridge
corepack pnpm build:unpack
corepack pnpm smoke:packaged
```

## 核心流程

1. 用户点击“开始信息摄取”。
2. 应用读取用户选定的整个显示器并监听麦克风音量。
3. 每次自然停顿产生一个语音段；后台边听下一段边整理上一段。
4. 用户结束摄取后，系统只询问真正阻塞执行的少量问题；简单、可逆、交付物明确的任务直接开始。
5. 内部执行器读取同一任务大脑，研究材料、调用工具、验证结果并回写进度。
6. 费用、外发、隐私、破坏性或不可逆操作必须获得明确授权。

详见 [桌面架构](docs/DESKTOP_ARCHITECTURE.md)、[信息摄取流程](docs/LIVE_KICKOFF_WORKFLOW.md) 与 [路线图](docs/ROADMAP.md)。

## 开源与上游

CyberColleague 是独立产品。桌面底座最初 fork 自 Cherry Studio，相关第三方许可与版权声明保留在 [LICENSE](LICENSE) 中；用户界面、任务流程、品牌和发行物均为 CyberColleague。上游代码只作为工程基础，不要求用户另装 Cherry Studio，也不暴露通用 Agent 配置页面。
