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

## 核心流程验收

待在可启动的桌面应用中，由真人完成一次共享屏幕和语音测试。使用一份可见的样例材料，请应用在本地生成一份有明确约束的清单。

1. 明确开启屏幕共享和麦克风，口述目标，检查共享状态、语音转写和引用的材料是否一致。
2. 结束摄取并保留一个会影响产物的待答问题。检查应用是否等待，再用真人语音回答并确认该回答进入原任务。
3. 观察执行与验证，打开产物对照原始材料及口头约束。重启后确认任务状态可以恢复。

用测试输出、任务记录和实际产物标注每项的结果。当前代码可以在召回时读取本地 Hermes 的 `MEMORY.md` 和 `USER.md`。完整增强记忆集成及长期记忆的可靠性仍待验证。
