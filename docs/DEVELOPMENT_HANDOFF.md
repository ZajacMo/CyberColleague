# CyberColleague 开发交接

## 产品与实现

用户共享桌面并口述工作目标。应用依据画面和语音建立项目上下文，补齐基本信息，深读材料并提出阻塞性问题，获得必要确认后使用工具执行、验证和交付。阶段之间共用目标、材料来源、决定、未答问题、执行记录和产物。用户可以纠正、暂停和恢复同一个任务。

Electron 主应用位于 `stage3-app/`，摄取和工作流 bridge 位于 `cybercolleague/`。现有代码包括桌面与麦克风摄取、语音分段和转写、共享任务状态、提问门控和执行工具。查看 [桌面架构](DESKTOP_ARCHITECTURE.md)、[启动会流程](LIVE_KICKOFF_WORKFLOW.md) 和 [路线图](ROADMAP.md)。

## 源码恢复

历史基线 `529077c` 缺少 `stage3-app/packages/ui/src/lib/utils.ts` 及 `entity-selector/parts/` 中的 `header.tsx`、`item-context-menu.tsx` 和 `multi-select-bar.tsx`。四个文件取自 Cherry Studio 同一版本，选择器主文件和类型定义均与本仓库逐字节匹配。[选择器上游提交](https://github.com/CherryHQ/cherry-studio/commit/4a8c548ecefa5721a07e121e3ad84624444352a3)

构建还发现坚果云 SSO 的 `index.mjs` 和 `index.d.mts` 缺失，已按兼容的上游版本恢复。根目录忽略规则为这三个目录放行。[坚果云 SSO 上游文件](https://github.com/CherryHQ/cherry-studio/tree/611944599f5567fe1a909ee8407d1fcd4e5cda78/src/main/services/nutstore/sso/lib)

## Windows 验证记录

- `corepack pnpm build` 通过。检查了产物里的 VAD 模型、音频 worklet 和 ONNX Runtime WASM 文件。
- `corepack pnpm build:bridge` 通过，生成的 Windows bridge 可响应 `ping`。
- Python 测试 507 项、UI 测试 295 项、桌面工作流测试 117 项通过。桌面测试包括真实 Python bridge 的会话隔离、重启恢复和自动化交付验证。
- Electron 以独立测试配置启动，主窗口成功渲染。Windows 安装包与真人屏幕语音流程仍待验收。

## 媒体启动回归

- 在按钮点击内发起屏幕请求，屏幕和麦克风获准后再重置任务。用户拒绝麦克风时，关闭已获得的屏幕流并保留旧任务。工作台关闭后才返回的流会立即停止。[MDN 屏幕共享激活要求](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getDisplayMedia)
- Electron 41 实测中，点击后等待 6.5 秒会失去用户激活，自定义处理器仍会收到请求。应用按 `request.userGesture` 拒绝无手势的请求。无匹配屏幕时传 `null`，Electron 41 会干净地拒绝，空对象会使回调抛错。后续升级 Electron 时要覆盖 `display-capture` 权限分类的变化。[Electron Session API](https://www.electronjs.org/docs/latest/api/session) [Electron 45 变更](https://www.electronjs.org/blog/electron-45-0)
- 在隔离的 Electron 窗口中，实际 AudioWorklet、Silero 模型与 ONNX Runtime WASM 处理一段合成音频，产生了一个 16 kHz WAV 语音段。真人麦克风、外部转写和从摄取到交付的真实体验仍待验收。[Silero VAD 浏览器部署](https://docs.vad.ricky0123.com/user-guide/browser/)
- Windows 生产构建通过，独立配置的主窗口成功渲染，渲染端经 IPC 收到打包版 Python bridge 的 `pong`。120 项工作流测试通过，包括 Python bridge 重启后以同一任务继续执行和验证。
- 跨重启扩展执行能力时，按原任务 ID 恢复。对可能产生副作用的操作持久化幂等键，在结果未知时先核查操作状态。[LangGraph 持久化](https://docs.langchain.com/oss/javascript/langgraph/persistence) [LangGraph 重试与幂等](https://docs.langchain.com/oss/javascript/langgraph/fault-tolerance)

## 核心流程验收

待在可启动的桌面应用中，由真人完成一次共享屏幕和语音测试。使用一份可见的样例材料，请应用在本地生成一份有明确约束的清单。

1. 明确开启屏幕共享和麦克风，口述目标，检查共享状态、语音转写和引用的材料是否一致。
2. 结束摄取并保留一个会影响产物的待答问题。检查应用是否等待，再用真人语音回答并确认该回答进入原任务。
3. 观察执行与验证，打开产物对照原始材料及口头约束。重启后确认任务状态可以恢复。

用测试输出、任务记录和实际产物标注每项的结果。当前代码可以在召回时读取本地 Hermes 的 `MEMORY.md` 和 `USER.md`。完整增强记忆集成及长期记忆的可靠性仍待验证。

## 豆包实时语音

第一轮可使用火山引擎 Seeduplex。开通服务后，在本机 PowerShell 用以下命令把凭据传给应用进程。[Seeduplex 接口与开通说明](https://docs.volcengine.com/docs/doubao-voice/end-to-end-real-time-voice-full-duplex-version?lang=zh)

```powershell
# 在 stage3-app 目录运行
$env:CYBERCOLLEAGUE_DOUBAO_API_KEY = Read-Host '火山引擎语音 API Key' -MaskInput
corepack pnpm dev
```

配置后，用户开启屏幕和麦克风，Electron 主进程才连接火山引擎。会话期间会发送麦克风 PCM 音频与最新屏幕 OCR 文本。音频以 20 ms 帧发送，回复音频流式播放，听到用户插话时停止当前播报。未配置该变量时沿用现有 Silero 和转写流程。

最终转写关联说话开始时的截图并写入原任务。上一轮模型回复以独立角色记录，作为后续口述的背景。说「先到这里」或「结束信息摄取」会收尾并进入现有调研流程，也可以点击结束按钮。阶段二及之后沿用现有语音链路。真实服务验收需记录停顿到首声、插话到停播，以及纠正内容是否进入原任务。

Windows 生产构建和 bridge 打包通过。新版窗口可启动并通过 IPC 访问 bridge。508 项 Python 测试和 69 项相关桌面测试通过。本机 Electron 使用合成信号和模拟事件验证了 PCM 分帧、24 kHz 播放和插话停播。火山引擎真实服务尚待配置凭据并进行真人联调。

## 架构改进与验证（2026-12-19）

1. **异步多路复用 Python bridge 与读路径纯净化**
   - `cybercolleague/bridge.py` 改为 `asyncio` 多路复用入口（`async_main` + `handle_request_async` / `handle_line_async`），按 `session_key` 串行化写操作，读请求（`ping`、`intake_status`、`get_checklist`、`deep_questions`、`brain_handoff`、`project_overview`、`memory_recall`、`task_pending`、`execution_status`）不等待写锁且跳过全量落盘；`intake_finalize` 的 `consolidator.flush()` 在异步模式下后台执行；`_write_json` 增加线程锁防并发交错；保持顶层仅依赖标准库以兼容 `python -S`。
   - 移除 `_project_overview` 内触发 LLM/写副作用的 `fill_checklist_from_conversation()` 调用；`cybercolleague/bridge_state.py` 仅在超出上限时执行 `stat()` 排序裁剪；`cybercolleague/workflow/brain.py` 在 `recall_memory` 中对列表做浅拷贝迭代。
2. **清单与守卫模块拆分瘦身 + 工作台状态对齐**
   - 将原 2,043 行 `information_checklist.py` 拆分为 `checklist_models.py`、`consequential_gate.py`（声明式规则表）、`intake_guardrails.py`（预编译正则、合并重复框架清理规则、通用化课程项目范围识别）及精简后的 `information_checklist.py`，保持全部既有导出与测试兼容。
   - 修复 `stage3-app/src/renderer/pages/settings/CyberColleagueWorkbench.tsx` 对 `SlotStatus.CONFIRMED` 约束项的过滤（同时兼容 `filled` 与 `confirmed`）。
3. **Windows 原生窗口语义感知**
   - `cybercolleague/context/desktop_observer.py` 补齐 Windows Win32 (`ctypes`) 前台窗口/进程/文件路径/页码提取与 `PAGE_CHANGED` 事件，新增 `poll_window_events()` 并按平台分发（非 macOS 跳过 AppleScript URL 查询）。
   - `bridge.py` 的 `ingest_desktop_capture` 支持 `probe_foreground_window`，`CyberColleagueService.ts` 已开启该标记；观测到的本地文件仅记录为已看到（不冒充深读）。
4. **工具执行硬边界门控与 Cherry Studio 上游隔离**
   - 新增 `stage3-app/src/main/services/cybercolleague/executionBoundaryGuard.ts` 并接入 `claudecode/index.ts` 的 `PreToolUse` / `canUseTool` 硬拦截（破坏性删除/重置、发布/部署、远程外发、全局安装、系统权限、密钥/工作区外写入统一弹出用户审批）。
   - 新增 `stage3-app/src/main/services/cybercolleague/upstreamBoundary.ts` 并在 `AnalyticsService.ts` 默认关闭继承自上游的遥测上报，新增模块引用与品牌字样边界测试。

**本轮验证结果：**
- Python：`uv run pytest -q` **515 passed**；`uv run ruff check cybercolleague scripts` **All checks passed!**；`uv run ruff format --check cybercolleague scripts` **91 files already formatted**。
- `stage3-app`：`corepack pnpm install --frozen-lockfile` 与 4 个内部工作区包构建通过；TypeScript 类型检查（`tsconfig.node.json`、`tsconfig.web.json`、`@cherrystudio/ai-core`）全部通过；main Vitest 10 个文件（**85 passed**，含真实 Python bridge 集成测试与新边界/隔离测试）；renderer Vitest 6 个文件（**44 passed**）。
- 本轮未执行新的 Windows 安装包打包或真人语音/共享屏幕联调。

## 开源高星化工程与体验闭环（2026-12-22 · v0.2.0）

1. **单密钥热重载快速配置与专用执行模型防漂移锁定**
   - `cybercolleague/config.py` 新增 `reload_settings()`，`cybercolleague/workflow/sample_handoff.py` 与 `cybercolleague/bridge.py` 新增只读自检 `runtime_status` 及免重启热重载 `reload_runtime_config`（保持 `python -S` 标准库冷启动兼容）。
   - `stage3-app/src/main/services/cybercolleague/ManagedExecutor.ts` 新增 `inspectExecutionModels()` 与 `getPinnedModelId`，在已有托管 Agent 会话上同步专用执行模型，并在指定模型失效时拒绝静默漂移到其他厂商模型。
   - `stage3-app/src/main/services/CyberColleagueService.ts` 与 `stage3-app/src/renderer/pages/settings/CyberColleagueSetupCard.tsx` 提供工作台内单密钥快速配置（Groq / OpenAI / Kimi + 可选豆包实时语音，以 `0600` 权限原子写入本地 `runtime.env`）。
2. **零密钥内置冲突核对样例与桌面壳层提纯**
   - 新增 [`examples/conflict-audit-demo/`](../examples/conflict-audit-demo/README.md)（`q4_launch_plan.md` 与 `vendor_quote_sheet.csv`），并在工作台空状态内置一键体验 `load_sample_task` / `resolve_sample_task`，真实落盘并校验 `q4_cost_latency_audit.md`。
   - `stage3-app/src/renderer/config/cybercolleagueNavigation.ts` 将默认导航聚焦为 `['cybercolleague', 'files']`，移除传统聊天客户端冗余标签页。
3. **README 用户交付视角重构、真机动态实录与跨平台自动发行基建**
   - 重写 [`README.md`](../README.md) 与 [`README.zh-CN.md`](../README.zh-CN.md)，嵌入打包版桌面端真实运行采集的动态演示 `docs/assets/live-workbench-demo.gif`，并同步更新 `website/` 下载入口。
   - 新增 [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)、[`.github/workflows/release.yml`](../.github/workflows/release.yml)（自动打包并校验 Windows x64 `.exe` 与 macOS arm64 `.dmg` / `.zip`）、[`CONTRIBUTING.md`](../CONTRIBUTING.md)、[`SECURITY.md`](../SECURITY.md) 与 Issue / PR 模板。
