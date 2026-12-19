<div align="center">

<img src="docs/assets/cybercolleague-icon.svg" width="84" height="84" alt="CyberColleague 图标" />

# CyberColleague（赛博同事）

**一个开源桌面 AI 同事：共享屏幕并听取中英文说明，只问真正阻塞执行的少量问题，自动调用工具完成工作，并在交付前严格验证。**

[![在线展示](https://img.shields.io/badge/在线展示-github.io-1f4b45?style=flat-square&logo=githubpages&logoColor=white)](https://zajacmo.github.io/CyberColleague/)
[![Pages 部署](https://img.shields.io/github/actions/workflow/status/ZajacMo/CyberColleague/pages.yml?branch=master&label=pages&style=flat-square)](https://github.com/ZajacMo/CyberColleague/actions/workflows/pages.yml)
[![平台](https://img.shields.io/badge/平台-macOS%20%7C%20Windows-2f4858?style=flat-square)](docs/DESKTOP_ARCHITECTURE.md)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![Electron](https://img.shields.io/badge/Electron-41-47848f?style=flat-square&logo=electron&logoColor=white)](stage3-app/package.json)
[![许可证](https://img.shields.io/badge/许可证-AGPL--3.0-e6a85c?style=flat-square)](LICENSE)

[在线展示](https://zajacmo.github.io/CyberColleague/) · [为什么做它](#为什么需要-cybercolleague) · [核心能力](#核心能力) · [系统架构](#系统架构) · [快速开始](#快速开始) · [文档索引](#文档索引) · [English](README.md)

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-workbench-dark.svg" />
  <img src="docs/assets/hero-workbench-light.svg" alt="CyberColleague 桌面工作台预览：三阶段导航、共享任务大脑侧栏、工具执行硬边界授权卡片与右下角实时屏幕语音摄取浮窗。" width="100%" />
</picture>

</div>

---

大多数 AI 工具仍然让人充当“上下文搬运工”：截屏、转写、复制粘贴、写长 Prompt、来回追问五轮，最后还要担心它没验证就自信交卷。

**CyberColleague** 把一次自然的“项目启动会”直接变成**可追溯、经验证的端到端交付**。你只需点击一次 **开始信息摄取**，像给真人同事交接一样翻看 PDF、代码和网页并口述需求；后台的 **共享任务大脑** 会连续串联理解 → 深读调研 → 工具执行 → 验证 → 交付，全程无需手动配置 Agent。

## 为什么需要 CyberColleague？

| 维度 | 常规聊天壳 | 一次性执行 Agent | **CyberColleague** |
| :--- | :--- | :--- | :--- |
| **上下文交接** | 手动复制粘贴、反复重讲背景 | 提前写好完整长 Prompt | 共享屏幕，边翻材料边自然口述 |
| **模糊需求澄清** | 要么盲猜硬做，要么抛表单问卷 | 隐式假设直接推进 | 简单任务零追问；复杂任务仅问 1–3 个有证据的阻塞点 |
| **感知诚实度** | 常把单页截图当成读完全文 | 后台过程黑箱不透明 | 严格区分 *只看到*、*已转写*、*已深读* 与 *已验证* |
| **跨阶段连续性** | 多轮对话/多阶段 Prompt 易断裂 | 单次交付即结束 | 持久化单一 `BrainSession`，支持跨重启恢复 |
| **安全边界** | 仅给建议或软性提示词约束 | 依赖系统提示自觉遵守 | `PreToolUse` / `canUseTool` 硬门控拦截高风险操作 |
| **交付标准** | 输出自信文本即算完成 | 未验证结果直接结束 | 未通过最新验证步骤，禁止进入 `DELIVERED` |

## 核心能力

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>时间对齐的屏幕与双语语音摄取</h3>
      一键开启整屏共享与麦克风监听（绝不请求摄像头）。基于 Silero VAD 按自然停顿分段，支持 Faster-Whisper / Groq / OpenAI-compatible 转写及可选豆包实时语音，并将每段口述绑定到说话当下的 <code>capture_id</code>。
    </td>
    <td width="50%" valign="top">
      <h3>反问卷式 95% 准备度门控</h3>
      内部动态信息清单在后台评估准备度，不把表单铺给用户。简单可逆任务直接开干；复杂任务按证据进行两轮克制追问，且在模型离线时不会对高风险操作自动放行。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>共享任务大脑（<code>BrainSession</code>）</h3>
      <code>quick_intake</code>、<code>deep_research</code> 与 <code>execution</code> 共用同一持久化状态源，记录目标、约束、来源、决策、验证证据与分层记忆（工作 / 上下文 / 调研 / 执行 / 长期）。新任务严格隔离，中断任务按 ID 恢复。
    </td>
    <td width="50%" valign="top">
      <h3>macOS / Win32 窗口语义感知</h3>
      除帧差分与原生 OCR 外，<code>DesktopObserver</code> 通过 macOS Accessibility 与 Windows Win32 API 提取前台应用名、窗口标题、文件路径与文档页码，产生结构化 <code>FILE_OPENED</code> 与 <code>PAGE_CHANGED</code> 事件。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>工具执行硬边界门控</h3>
      <code>executionBoundaryGuard.ts</code> 在工具调用前执行确定性拦截而非仅靠 Prompt 约束。工作区读写与常规检查自动放行；递归删除、<code>git push</code>、发布部署、外发 POST、全局安装、密钥及工作区外写入必须经用户授权。
    </td>
    <td width="50%" valign="top">
      <h3>异步多路复用 Python Bridge</h3>
      <code>cybercolleague/bridge.py</code> 采用 <code>asyncio</code> 多路复用 JSON-RPC 循环：读请求（<code>project_overview</code>、<code>intake_status</code>、<code>brain_handoff</code>）无阻塞且跳过落盘，写操作按会话加锁，记忆压缩后台异步刷盘，并保持标准库冷启动。
    </td>
  </tr>
</table>

> **运行时说明：** 阶段三使用 Claude Agent SDK 作为工具循环运行时，实际模型由应用内的专用执行配置决定——例如 `deepseek:deepseek-v4-flash` 调用 DeepSeek 端点，而非 Anthropic Claude 模型。

## 工作流程

1. **开始信息摄取**：一次点击请求录屏与麦克风权限（不请求摄像头），打开紧凑的右下角状态浮窗。
2. **边看边讲**：自由打开 PDF、仓库、表格或网页并用中英文口述。自然停顿自动分段并与当时画面绑定。
3. **少量澄清**：结束摄取后，明确且可逆的任务直接启动；存在冲突或高风险时，只提出真正改变执行方向的阻塞问题。
4. **深入研究**：后台完整读取材料、交叉验证、标注来源摘录，必要时提出 1–3 个决策问题。
5. **受控执行**：准备度 ≥ 95% 且无授权阻塞后，内部执行器在隔离工作区内自动规划并调用工具。
6. **验证与交付**：最后一次工具动作后必须通过验证方可交付；验证失败自动定位原因并返工重试，绝不假装完成。

## 系统架构

<p align="center">
  <img src="docs/assets/architecture-flow.svg" alt="CyberColleague 三层架构图：实时多模态感知、异步 Python JSON-RPC BrainSession Bridge、受控桌面执行器与硬权限门控。" width="100%" />
</p>

```text
CyberColleague/
├── cybercolleague/          # 打包进桌面端的 Python 摄取、感知与工作流 bridge
│   ├── agent/               # 模型适配与可操控执行句柄
│   ├── context/             # 屏幕、Win32/macOS 窗口语义、OCR 与材料深读
│   ├── memory/              # 分块记忆压缩与分层存储
│   ├── voice/               # 录音、VAD 与 STT 适配
│   └── workflow/            # BrainSession、清单模型、高风险门控与守卫
├── stage3-app/              # Electron 41 + React 19 + TypeScript 桌面应用
│   ├── src/main/            # 主进程、ManagedExecutor、硬边界门控、MCP 与数据层
│   ├── src/renderer/        # 安静浅色优先的三阶段工作台界面
│   ├── src/shared/          # IPC 通道、schema 与共享类型
│   └── packages/            # 应用引用的工作区包
├── website/                 # 零构建交互式双语 GitHub Pages 展示站
├── docs/                    # 架构文档、启动会流程、路线图与 SVG 图表
├── PRODUCT.md               # 产品原则与无障碍目标
└── DESIGN.md                # 视觉规范与布局约束
```

本地运行数据（`data/`、`.env`、截图、任务记忆、测试材料与构建输出）均严格保留在本机，不会进入 Git 仓库。

## 快速开始

### Python Bridge

```bash
uv sync --extra dev --extra voice
uv run pytest
uv run ruff check cybercolleague scripts
uv run ruff format --check cybercolleague scripts
```

模型与语音环境变量见 [`.env.example`](.env.example)（含可选的豆包 Seeduplex 实时语音变量 `CYBERCOLLEAGUE_DOUBAO_API_KEY`）。桌面端日常使用时，Provider 在应用设置内管理并保存于本地数据库。

### 桌面应用

```bash
cd stage3-app
corepack pnpm install --frozen-lockfile
corepack pnpm dev
```

构建与质量检查：

```bash
corepack pnpm typecheck
corepack pnpm build:check
corepack pnpm build
```

打包当前平台：

```bash
corepack pnpm build:bridge
corepack pnpm build:unpack
corepack pnpm smoke:packaged
```

## 文档索引

| 文档 | 内容 |
| :--- | :--- |
| [在线展示页（`github.io`）](https://zajacmo.github.io/CyberColleague/) | 可交互三阶段工作台演示与双语产品主页 |
| [PRODUCT.md](PRODUCT.md) | 目标用户、产品原则、反例约束与 WCAG 2.1 AA 标准 |
| [DESIGN.md](DESIGN.md) | 语义色彩、布局规范、动效节奏与无障碍要求 |
| [docs/LIVE_KICKOFF_WORKFLOW.md](docs/LIVE_KICKOFF_WORKFLOW.md) | 启动会状态机、95% 准备度权重与同事行为准则 |
| [docs/BRAIN_SESSION_ARCHITECTURE.md](docs/BRAIN_SESSION_ARCHITECTURE.md) | 共享任务大脑状态模型与核心不变量 |
| [docs/DESKTOP_ARCHITECTURE.md](docs/DESKTOP_ARCHITECTURE.md) | Electron / IPC / Python bridge 边界、权限与签名策略 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 第一版内测门槛、后续规划与明确边界 |
| [docs/DEVELOPMENT_HANDOFF.md](docs/DEVELOPMENT_HANDOFF.md) | 开发交接记录与实测验证基线 |

## 开源与上游

CyberColleague 基于 [AGPL-3.0 许可证](LICENSE) 开源。桌面底座最初 fork 自 Cherry Studio，相关第三方许可与版权声明完整保留在 [LICENSE](LICENSE) 中。继承自上游的遥测默认禁用（`upstreamBoundary.ts`），通用 Agent 配置入口已隐藏，所有产品界面、工作流、品牌与发行物均归 CyberColleague 独立维护。
