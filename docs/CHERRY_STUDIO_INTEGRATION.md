# CyberColleague 桌面执行底座（内部工程说明）

> CyberColleague 是独立产品，用户安装、看到和使用的都只有 CyberColleague。
> Cherry Studio fork 仅作为内部 Electron、模型连接、工具权限和跨平台打包底座；
> 不要求用户安装 Cherry Studio、接入另一个应用或手动创建 Agent。

## 1. 内部底座的关键事实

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

### 路径 A（早期验证方案）：CyberColleague 作为**外部 MCP server**
早期用独立 stdio MCP 验证了能力边界，但这不是最终用户安装方式。

- **早期验证方式**：在开发底座里加一个 MCP server 配置：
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
- **优点**：CyberColleague 能力可单独跑和测试，边界清楚。
- **缺点**：跨进程，屏幕观察的实时性受 MCP 调用节奏限制（但阶段1的轮询本就是几秒级，可接受）。

### 路径 B（当前产品方案）：作为 **in-memory 内置 server**
仿 `src/main/mcpServers/filesystem/` 写一个 TS 实现，在 `factory.ts` 注册。
- **优点**：零配置、性能好、和 Cherry 深度集成。
- **代价**：需要维护 fork 和 Python bridge，但可以交付一个完全属于 CyberColleague 的 App。

### 路径 C：内部执行器复用
底层可以复用既有 Agent System 执行代码，但由 CyberColleague 自动调度。用户界面不出现通用 Agent 配置页，也不要求用户理解多 Agent。

## 3. 当前落地方式

1. CyberColleague 以第一方导航入口、品牌、窗口和安装包交付。
2. 屏幕与语音摄取由产品界面的一个按钮统一启动和结束。
3. Python bridge 管理共享大脑、工作流、屏幕记录和本地语音转写。
4. 内部执行器通过 in-memory MCP 读取同一个任务大脑并回写结果。
5. 多 Agent、清单权重和推理过程默认隐藏，只展示必要问题、进度、权限和验证结果。

### 当前已暴露给内部执行器的 CyberColleague MCP tools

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

这意味着阶段三执行不再需要消费阶段一/二拼出来的一次性 prompt；内部执行器
可以在执行前读 `brain_handoff`，执行后继续用 `brain_memory` 或后续
tool result 入口写回同一个 brain session。

当前长期记忆召回会读取 Hermes built-in memory：
`~/.hermes/memories/MEMORY.md` 和 `~/.hermes/memories/USER.md`（可用
`CYBERCOLLEAGUE_HERMES_MEMORY_DIR` 覆盖），并继续复用 Cherry 已接入的
`agent-memory` 工作区文件。后续接 Hermes external memory providers 时，应保持
`brain_recall_long_term` 对共享大脑 `long_term` 层的写入契约不变。

## 4. 待确认 / 风险
- Kimi Coding 端点能否驱动 Cherry 的 Agent System（它要求 Anthropic 端点；Kimi 是 Anthropic Messages 兼容，需实测）。
- MCP 在 agent 模式下有 session 间连接稳定性的已知问题（工具上一轮可见、下一轮丢失）——接入后要测。
- 上游底座升级必须经过产品回归，不能重新暴露 Cherry 品牌、通用 Agent 页面或无关设置。

## 参考
- DeepWiki: CherryHQ/cherry-studio 的 `4.2-agent-system`、`6.1-mcp-architecture`、`6.2-mcp-server-management`、`6.4-mcp-prompts-and-resources`
- 源码：`src/main/services/MCPService.ts`、`src/main/mcpServers/factory.ts`
