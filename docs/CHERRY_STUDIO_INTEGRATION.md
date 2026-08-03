# Cherry Studio 接入方案（阶段3 执行层）

> 调研日期：2026-06-01。基于 Cherry Studio 官方源码结构（CherryHQ/cherry-studio）。
> 最终目标：阶段3"动手做"复用 Cherry Studio 的执行/UI/多 agent 能力，CyberColleague
> 只保留自研的"信息摄取 + 三阶段协作流"，把它作为 Cherry Studio 的一个能力来源接入。

## 1. Cherry Studio 关键事实（决定接入方式）

- **技术栈**：Electron + React + TypeScript（97.8% TS），pnpm monorepo。源码在 `src/main`（主进程）和 `src/renderer`（UI）。
- **两套子系统**：
  - **Chat**：普通多 provider 对话（OpenAI/Anthropic/DeepSeek/Kimi…）。
  - **Agent System**：基于 **Anthropic Claude Agent SDK** 的自主 agent，支持多步任务、文件操作、代码执行，独立 session/权限/进程隔离。**仅支持 Anthropic 端点的模型**（Kimi Coding 是 Anthropic Messages 兼容，理论可用）。Agent 执行需要 Cherry 内部 API server 运行（提供 OpenAI 兼容端点给 Claude Agent SDK）。
- **MCP 是首要扩展机制**：Cherry 对 Model Context Protocol 全面支持，这是我们接入的**最干净的点**。
- **工具权限**：13 个内置工具，按风险分自动/手动批准。注意 MCP 协议本身**没有"工具风险等级"概念**——这正好是我们 `execution_boundary`（spend/deploy 等维度的 auto/ask）能补的价值。

### 关键源码路径（接入时看这些）
| 路径 | 作用 |
|---|---|
| `src/main/services/MCPService.ts` | MCP 连接管理核心（4 种传输：In-Memory / Stdio / SSE / HTTP Streaming） |
| `src/main/mcpServers/factory.ts` (≈L20-63) | `createInMemoryMCPServer` 工厂，注册内置 in-memory server |
| `src/main/mcpServers/filesystem/` | 内置 server 范例（server.ts + tools/ + types.ts） |
| `src/renderer/src/store/mcp.ts` (≈L112-236) | 内置 server 注册表（Brave/Filesystem/Python…） |
| `src/renderer/src/pages/settings/MCPSettings/McpSettings.tsx` | MCP 配置 UI |

## 2. 三种接入路径（按推荐度排序）

### 路径 A（推荐，解耦）：CyberColleague 作为**外部 MCP server**
把 CyberColleague 的能力（屏幕观察、阶段1摄取、阶段2提问、CaptureStore 回溯）暴露成一个 **stdio MCP server**，Cherry Studio 通过 MCP 配置接入。

- **怎么接**：在 Cherry 里加一个 MCP server 配置：
  ```json
  {
    "name": "cybercolleague",
    "type": "stdio",
    "command": "python",
    "args": ["-m", "cybercolleague.mcp_server"]
  }
  ```
- **要写**：一个 `cybercolleague/mcp_server.py`，用 MCP Python SDK（`mcp` 包）暴露 tools，例如：
  - `observe_screen()` → 返回当前屏幕的 VLM 描述（复用 ScreenObserver）
  - `get_glanced_material()` → 返回已摄入的屏幕/对话材料
  - `pending_questions()` → 返回阶段2攒的澄清问题
  - `recall_captures(query)` → 从 CaptureStore 回溯历史帧/描述
- **当前仓库实现**：`stage3-app/src/main/mcpServers/cybercolleague.ts`
  已经作为 Cherry 内置 SDK MCP server 注入 agent，并通过
  `CyberColleagueService` 调 Python JSON-RPC bridge。
- **优点**：CyberColleague 完全独立、可单独跑/测试；不碰 Cherry 源码；升级互不影响。**最符合"少造轮子、只造插件"。**
- **缺点**：跨进程，屏幕观察的实时性受 MCP 调用节奏限制（但阶段1的轮询本就是几秒级，可接受）。

### 路径 B：作为 **in-memory 内置 server**（需要 fork Cherry）
仿 `src/main/mcpServers/filesystem/` 写一个 TS 实现，在 `factory.ts` 注册。
- **优点**：零配置、性能好、和 Cherry 深度集成。
- **缺点**：要 fork Cherry 源码、用 TS 重写我们的 Python 逻辑（或通过子进程桥接），维护成本高。**不推荐第一版。**

### 路径 C：复用 Cherry 的 **Agent System 执行**，CyberColleague 只供上下文
让 Cherry 的 Claude-Agent-SDK agent 做阶段3 执行（跑代码/改文件），CyberColleague 通过路径 A 的 MCP server 给它喂阶段1/2 的上下文和问题。
- 这其实是 **A + Cherry 自带 agent** 的组合，是最终形态：**我们管"看和理解"，Cherry 管"动手做"。**

## 3. 推荐落地顺序（阶段3）

1. **先写 `cybercolleague/mcp_server.py`**（路径 A）：用 `mcp` Python SDK 把现有能力暴露成 stdio MCP server。先 2-3 个只读 tool（observe_screen / get_material / pending_questions），不涉及危险操作。
2. **在 Cherry Studio 里配置接入**（上面的 stdio 配置），验证 Cherry 的 agent 能调到我们的 tool。
3. **再加执行类 tool**，并用我们的 `execution_boundary` 给它们标 auto/ask（补 MCP 缺失的风险分级）——涉及钱/不可逆的走 ask。
4. 最终：Cherry agent 负责执行，CyberColleague 负责摄取+理解+把关边界。

### 当前已暴露给 Cherry Agent 的 CyberColleague MCP tools

| Tool | 用途 |
|---|---|
| `health_check` | 检查 CyberColleague Python bridge 是否在线，并返回 cwd/python 诊断信息 |
| `brain_start` | 初始化同一个三阶段共享大脑，并建立第一阶段信息清单 |
| `start_task` | 开始任务并生成第一层信息清单 |
| `ingest_info` | 将用户说明/材料填入清单 |
| `get_checklist` | 查看已知/缺失信息 |
| `ask_missing` | 生成仍需询问的关键问题 |
| `study_material` | 阶段二深读材料 |
| `brain_phase` | 切换共享大脑阶段 |
| `brain_memory` | 写入 working/context/research/execution/long_term 记忆 |
| `brain_recall_long_term` | 从当前 agent workspace 的 `memory/FACT.md` / `memory/JOURNAL.jsonl` 召回长期记忆并写入 long_term |
| `brain_handoff` | 给 Cherry/Hermes 执行器读取共享大脑 handoff |

这意味着阶段三执行不再需要消费阶段一/二拼出来的一次性 prompt；Cherry
agent 可以在执行前读 `brain_handoff`，执行后继续用 `brain_memory` 或后续
tool result 入口写回同一个 brain session。

当前长期记忆召回先复用 Cherry 已接入的 `agent-memory` 工作区文件，作为
Hermes-compatible provider。真正的 Hermes GitHub 代码还没有接入；后续应把
`brain_recall_long_term` 底层 provider 替换/扩展到 Hermes，同时保持对共享大脑
`long_term` 层的写入契约不变。

## 4. 待确认 / 风险
- Kimi Coding 端点能否驱动 Cherry 的 Agent System（它要求 Anthropic 端点；Kimi 是 Anthropic Messages 兼容，需实测）。
- MCP 在 agent 模式下有 session 间连接稳定性的已知问题（工具上一轮可见、下一轮丢失）——接入后要测。
- 是否要 fork Cherry：第一版走路径 A 不 fork；若要深度集成再考虑 B。

## 参考
- DeepWiki: CherryHQ/cherry-studio 的 `4.2-agent-system`、`6.1-mcp-architecture`、`6.2-mcp-server-management`、`6.4-mcp-prompts-and-resources`
- 源码：`src/main/services/MCPService.ts`、`src/main/mcpServers/factory.ts`
