<div align="center">

<img src="docs/assets/cybercolleague-icon.svg" width="84" height="84" alt="CyberColleague 图标" />

# CyberColleague（赛博同事）

**像给真人同事交接一样讲清任务，直接拿到验算过的交付成果。**

共享屏幕并用中英文边翻材料边口述——CyberColleague 会完整深读原始文件、只在改变结果走向的关键分歧处带证据找你拍板、在本地完成工作，并在交卷前严格自检。

[![下载最新版本](https://img.shields.io/github/v/release/ZajacMo/CyberColleague?include_prereleases&label=%E4%B8%8B%E8%BD%BD%E5%AE%89%E8%A3%85%E5%8C%85&logo=github&style=flat-square&color=1f4b45)](https://github.com/ZajacMo/CyberColleague/releases/latest)
[![CI 状态](https://img.shields.io/github/actions/workflow/status/ZajacMo/CyberColleague/ci.yml?branch=master&label=ci&style=flat-square)](https://github.com/ZajacMo/CyberColleague/actions/workflows/ci.yml)
[![在线交互演示](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E6%BC%94%E7%A4%BA-github.io-265c53?style=flat-square&logo=githubpages&logoColor=white)](https://zajacmo.github.io/CyberColleague/)
[![支持平台](https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-macOS%20%7C%20Windows-2f4858?style=flat-square)](https://github.com/ZajacMo/CyberColleague/releases/latest)
[![开源协议](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-AGPL--3.0-e6a85c?style=flat-square)](LICENSE)

[**下载客户端（Windows & macOS）**](https://github.com/ZajacMo/CyberColleague/releases/latest) · [在线交互展示](https://zajacmo.github.io/CyberColleague/) · [真实交付场景](#交到你手里的成果) · [2 分钟开箱体验](#2-分钟快速体验) · [开发者架构](#开发者与系统架构) · [参与贡献](CONTRIBUTING.md) · [**English**](README.md)

<br />

<img src="docs/assets/live-workbench-demo.gif" alt="真实运行的 CyberColleague 桌面工作台实录：单密钥快速配置、跨文档红线冲突原文定位、一键决策拍板与本地文件写入后校验交付。" width="100%" />

</div>

---

大多数 AI 工具至今仍在把人当成“上下文搬运工”：截屏、摘抄粘贴、憋一段 500 字的提示词、回答一串冗长问卷，最后还得自己逐行核对它自信输出的内容有没有算错或漏项。

**CyberColleague** 把繁琐的提示词工程变成一次自然的 **2 分钟口头交接**。打开你的 PDF、表格、代码或网页，点击 **开始新任务** 边翻边讲；复杂的编排全部退居幕后，回到你桌面上的是一份经过交叉核对、来源可查的本地成品文件。

## 交到你手里的成果

| 典型场景 | 你只需怎样交接 | 交付到你手里的成品 | 为什么能省掉返工 |
| :--- | :--- | :--- | :--- |
| **1. 方案与报价红线冲突核对**（[内置可复现样例](examples/conflict-audit-demo/README.md)） | 在屏幕上打开上线方案与供应商报价表，口述“帮我核对能不能卡住预算和延迟红线，出立项报告”。 | 经算术与红线复核的核对报告（`q4_cost_latency_audit.md`），自动揪出跨表矛盾并附完整对比表。 | 动笔前先做跨文档交叉校验；遇到红线冲突只带证据问 **1 个关键取舍**，不抛冗长表单。 |
| **2. 科研实验数据核对与对比报告** | 翻看参考论文 PDF、实验结果 CSV 和脚本目录，口述需要对比的指标与输出格式。 | 修复并跑通的评估脚本 + 重新生成的图表 + 每个数字都标明日志与页码出处的分析报告。 | 绝不编造实验数字；只在屏幕上瞥过一页的材料会诚实标注，绝不冒充已读全文。 |
| **3. 多页规范驱动的代码与项目交付** | 滚动浏览十几页需求规范 PDF 与起始代码库，口头交代核心限制。 | 通过本地测试的代码实现 + 逐条对照规范必选条款核验通过的交付说明。 | 动手前读完全文，避免写完才发现第 8 页藏着一条硬性限制而推倒重来。 |

## 体验有何不同

| 你真正关心的环节 | 常规聊天框 | 黑盒自动化 Agent | **CyberColleague** |
| :--- | :--- | :--- | :--- |
| **交接手头杂乱资料** | 自己截屏、复制粘贴、整理长背景 | 必须提前写好严密的长提示词 | **共享屏幕，边翻文件边自然口述** |
| **对待长文档与代码库** | 看片段猜全文，常把单张截图当整份文档 | 后台黑箱运行，不知道它到底读了什么 | **后台深读全文，诚实区分“仅瞥见画面”与“已深读原文”** |
| **遇到模糊或矛盾信息** | 要么盲猜硬做，要么甩出十几个问题让你填表 | 悄悄按错误假设往下做，最后全盘返工 | **清晰任务零追问；发现冲突带原文摘录找你拍板** |
| **最终交付标准** | 给一堆建议文本，还得你自己拼装验证 | 跑完就报“已完成”，不管脚本报错或数字对不上 | **落盘后必须通过验证才算交付；未通过自动排查重做** |
| **文件与外部操作安全** | 安全只是因为它碰不到你的本地项目 | 宽泛终端权限主要靠提示词软性约束 | **任务目录内自主读写；删除、推送、外发、密钥操作硬拦截审批** |
| **跨天中断与续接** | 多开几个会话就丢失上下文和约束 | 单次运行结束即重置 | **目标、红线约束、来源与已验证进展跨重启完整保留** |

## 靠谱同事的六个工作习惯

- **边看边讲，免整理交接**：用中文或英文按正常语速翻看文档、表格与代码（全程绝不请求摄像头权限），每句话都会自动对应到说话那一刻屏幕上的画面。
- **读了多少就说多少**：只在屏幕上扫到第 3 页就如实记为“仅看到第 3 页”，后台深读完原文件才标记“已深读”，每条结论都可展开查看原文摘录。
- **拒绝问卷轰炸**：简单可逆的任务直接动手；两份材料数据打架时，把双方原文摆在一起，只问那 1 个决定走向的选择题。
- **单密钥快速配置 & 专用执行模型不漂移**：在工作台顶部 **快速配置** 填入 **1 个** Groq 或 OpenAI 兼容密钥，即可同时点亮「读屏与材料理解」和「中英文 Whisper 语音转写」（无需手动改 `.env`）；专用执行模型直接可见、可切换，停用时明确提示，绝不静默漂移到其他模型。
- **清晰的安全硬边界**：隔离任务目录内的草拟与自检顺畅执行；一旦涉及递归删除、`git push`、部署发布、外部请求或敏感路径写入，必定暂停等待你点击批准。
- **先自检，后交卷**：最后一次工具动作后必须通过结果核验才会进入已交付状态。

## 2 分钟快速体验

### 方式一：直接下载桌面安装包（推荐）

1. 前往 [**GitHub Releases**](https://github.com/ZajacMo/CyberColleague/releases/latest) 下载对应系统的安装包：
   - **Windows (x64)**：`CyberColleague-0.2.0-x64-setup.exe`（或免安装便携版 `.exe`）
   - **macOS (Apple Silicon)**：`CyberColleague-0.2.0-arm64.dmg`
2. **零密钥开箱体验**：打开应用后直接点击工作台上的 **体验冲突核对样例**，亲眼查看它如何定位 [`q4_launch_plan.md`](examples/conflict-audit-demo/q4_launch_plan.md) 与 [`vendor_quote_sheet.csv`](examples/conflict-audit-demo/vendor_quote_sheet.csv) 之间的预算/延迟矛盾、只问 1 个取舍问题，并在本地生成经自检核验的 `q4_cost_latency_audit.md`。
3. **30 秒开启真人交接**：展开工作台顶部的 **快速配置**，粘贴 **1 个 API Key**（例如 Groq 或 OpenAI 兼容密钥，一次开启视觉理解 + Whisper 语音），并在 **模型服务** 中启用执行模型，即可点击 **开始新任务** 共享屏幕交接真实工作。

### 方式二：从源码运行（开发者）

环境要求：**Python 3.10+**（含 [`uv`](https://docs.astral.sh/uv/)）与 **Node.js 22+**（开启 `corepack`）。

```bash
# 1. Python 摄取与工作流核心
uv sync --extra dev --extra voice
uv run pytest -q

# 2. Electron 桌面工作台
cd stage3-app
cp -n .env.example .env || true
corepack pnpm install --frozen-lockfile
corepack pnpm packages:build
corepack pnpm dev
```

<details>
<summary><strong>在本地打包原生桌面客户端</strong></summary>

```bash
cd stage3-app
corepack pnpm build:bridge
corepack pnpm build:unpack
corepack pnpm smoke:packaged
```

</details>

## 开发者与系统架构

<p align="center">
  <img src="docs/assets/architecture-flow.svg" alt="CyberColleague 三层架构图：实时多模态感知、异步 Python JSON-RPC BrainSession Bridge、受控桌面执行器与硬权限门控。" width="100%" />
</p>

<details>
<summary><strong>展开代码目录地图与核心工程设计</strong></summary>

```text
CyberColleague/
├── cybercolleague/          # 高内聚 Python 核心（约 90 个文件）：摄取、准备度、材料深读与 JSON-RPC 桥接
│   ├── agent/               # 多模态模型适配与可操控执行句柄
│   ├── context/             # 屏幕帧、Win32/macOS 窗口语义提取、OCR 与文档解析
│   ├── memory/              # 分块后台记忆整理与分层存储
│   ├── voice/               # 录音、VAD 与 Whisper / 豆包实时语音适配
│   └── workflow/            # BrainSession、95% 准备度清单、高风险门控与内置冲突核对样例
├── stage3-app/              # Electron 41 + React 19 + TypeScript 桌面工作台
│   ├── src/main/            # CyberColleagueService、防漂移 ManagedExecutor 与 executionBoundaryGuard.ts
│   ├── src/renderer/        # 安静浅色优先的三阶段工作台、单密钥快速配置与授权提示
│   └── src/shared/          # 类型化 IPC 通道与共享定义
├── examples/                # 可复现交接样例（conflict-audit-demo）
├── website/                 # 零构建交互式双语 GitHub Pages 展示站
├── docs/                    # 启动会流程、系统架构文档、路线图与视觉资产
├── CONTRIBUTING.md          # 贡献者快速上手指南（无需通读整个桌面壳即可开发核心模块）
└── SECURITY.md              # 本地隐私承诺与工具执行安全边界策略
```

核心工程不变量：
- **异步多路复用桥接器（`cybercolleague/bridge.py`）**：标准库冷启动（`python -S` 测试保障），读路径无锁免落盘（`project_overview`、`runtime_status`、`intake_status`），按会话加写锁，支持 `runtime.env` 热重载免重启。
- **共享任务状态（`BrainSession`）**：快速了解、深入研究、执行验证三阶段读写同一持久化状态源，拒绝靠一次性摘要提示词传话。
- **确定性工具硬边界（`executionBoundaryGuard.ts`）**：在 `PreToolUse` / `canUseTool` 层拦截破坏性、外发、越界及凭证写入操作。

</details>

## 文档与社区

| 资源 | 说明 |
| :--- | :--- |
| [在线交互展示页（`github.io`）](https://zajacmo.github.io/CyberColleague/) | 浏览器内可点击体验的中英双语三阶段工作台 |
| [内置跨文档冲突核对样例](examples/conflict-audit-demo/README.md) | 2 分钟复现“发现跨表冲突 → 1 次拍板 → 验算交付” |
| [PRODUCT.md](PRODUCT.md) 与 [DESIGN.md](DESIGN.md) | 产品原则、反问卷追问规范与安静浅色视觉系统 |
| [docs/LIVE_KICKOFF_WORKFLOW.md](docs/LIVE_KICKOFF_WORKFLOW.md) | 启动会状态机、95% 准备度机制与同事协作准则 |
| [docs/DESKTOP_ARCHITECTURE.md](docs/DESKTOP_ARCHITECTURE.md) | Electron / IPC / Python 桥接边界、权限与签名 |
| [CONTRIBUTING.md](CONTRIBUTING.md) 与 [SECURITY.md](SECURITY.md) | 贡献指南、本地测试命令与安全漏洞报告方式 |

## 开源协议与上游致谢

CyberColleague 基于 [AGPL-3.0 许可证](LICENSE) 开源。桌面壳层最初派生自 Cherry Studio，完整保留了 [LICENSE](LICENSE) 中的第三方版权与许可声明；继承自上游的遥测已默认关闭（`upstreamBoundary.ts`），传统聊天客户端冗余导航已精简隐藏，所有 CyberColleague 产品界面、工作流、品牌与发行安装包均独立维护。
