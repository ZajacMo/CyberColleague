# CyberColleague 技术架构 — 三阶段端到端科研助手

## 0. 产品定位：学长派任务给学弟

CyberColleague 不是会议机器人，而是一个**端到端的科研协作者**。心智模型是
"学长派任务给学弟"：用户（学长）没时间推进某项科研工作，于是把已经做了一半的
工作交给 CyberColleague（学弟），让它接着做完，最终把结果交回来——而不是每一步
都要用户批准。

它强调三件事：

1. **快速摄入**：用户随便讲几句、打开 PDF/代码给它看一眼，它就能理解大意。
2. **主动而克制地提问**：不确定时它会问，但不会问得太频繁；大部分时候自己去
   调研、去做。涉及钱（租 GPU、付费）这类敏感动作才必须提前问。
3. **端到端执行**：理解任务后自主推进，做完给结果，中途最多打断用户两三次。

底层基于 Hermes Agent 框架（Agent Loop / 工具 / 网关 / 记忆），执行层与 UI 计划
复用 Cherry Studio。**真正自研的是"信息摄取 + 三阶段协作流"这一层**，对应
`cybercolleague/context/` 与 `cybercolleague/workflow/`。

## 1. 三阶段协作流

```
┌───────────────────────────────────────────────────────────────────────┐
│ 阶段 1：信息摄取（两层）                                                 │
│                                                                         │
│  第一层 GLANCED —— 对话进行中的浅摄入（低延迟）                          │
│   用户边讲边打开 PDF/代码/屏幕；助手以最快速度抓大意，                    │
│   目的是用户讲完能立刻提问、不必等待。材料默认标记 GLANCED。              │
│                                                                         │
│  第二层 STUDIED —— 对话结束后的深度精读                                  │
│   助手自己把用户提到的材料读透。这一层才真正产生澄清问题。                │
└───────────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌───────────────────────────────────────────────────────────────────────┐
│ 阶段 2：自主消化（DIGESTING 状态）                                       │
│                                                                         │
│  精读 GLANCED 材料 → 启发式生成澄清问题 → 按风格进队列（不逐个打断）      │
│  精读结束（或用户主动问"你有什么问题"）→ 一次性 flush 出整批问题          │
│  高成本问题（涉钱/不可逆）永远破例，立即问                               │
│                                                                         │
│  ClarificationStyle 个性化：DEFER（默认攒着）/ BALANCED / INTERRUPT      │
└───────────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌───────────────────────────────────────────────────────────────────────┐
│ 阶段 3：动手做（READY_TO_ACT → ACTING → VERIFYING → DELIVERED）          │
│                                                                         │
│  端到端执行，不要求每步批准。执行边界（execution_boundary）区分          │
│  "自主直接做" vs "必须先问"：租卡/付费/推代码默认 ask，其余 auto。        │
│  打断预算（interrupt_budget）约束执行期最多问几次。                       │
└───────────────────────────────────────────────────────────────────────┘
```

## 2. 状态机

`workflow/state.py` 的 `TaskStatus`：

```
NEW → UNDERSTANDING → NEEDS_CLARIFICATION → DIGESTING → READY_TO_ACT
    → ACTING → VERIFYING → (NEEDS_REVIEW) → DELIVERED → DONE
                                          ↘ WAITING_FOR_USER
```

- `DIGESTING`：阶段 2 的精读阶段。进入后澄清问题进队列而非立即抛出。
- `READY_TO_ACT` / `ACTING` / `VERIFYING`：阶段 3 的执行—验证循环。
- `WAITING_FOR_USER`：被高成本问题或 review 阻塞，等用户输入。

## 3. 自研模块清单

### 3.1 `context/` —— 信息摄取与事件

| 文件 | 职责 |
|------|------|
| `intake.py` | `ContextItem`（材料）、`ContextSource`（PDF/CODE/SCREEN/…）、`ContextRole`（GOAL/CONSTRAINT/PROBLEM/…）、`ContextImportance`、`IntakeDepth`（GLANCED/STUDIED）、`WorkspaceContext` 集合与排序 |
| `events.py` | append-only 事件日志：`USER_OPENED_RESOURCE` / `ASSISTANT_ASKED` / `USER_ANSWERED` / `USER_CORRECTED_ASSISTANT` 等，用于重建上下文时间线 |

**两层摄入的关键 API**：
- `ContextItem.mark_glanced()` / `mark_studied()` / `needs_deep_read()`
- `WorkspaceContext.get_unstudied_material()` —— 返回只扫过、还没精读的工作材料

### 3.2 `workflow/` —— 三阶段协作流

| 文件 | 职责 |
|------|------|
| `state.py` | `TaskStatus` 状态机、`WorkSession`（目标/已知事实/打断预算） |
| `session.py` | `WorkflowSession`：绑定状态+上下文+事件+消化队列，提供 `begin_digestion` / `raise_question` / `finish_digestion` / `set_clarification_style` 等生命周期方法 |
| `digestion.py` | **阶段 2 核心**：`ClarificationStyle`、`DigestionQueue`、`should_surface_now` / `should_flush_queue` 决策、`generate_digestion_questions` 启发式问题生成 |
| `clarification.py` / `clarification_policy.py` | 澄清问题生成与去重、`InterruptCost`、按会话状态选问题 |
| `guidance.py` | 把状态翻译成助手/UI 的"下一步动作"（ask / observe / execute / verify / deliver），含 source-specific 提问与检查提示 |
| `execution_boundary.py` | **阶段 3 边界**：哪些维度 auto、哪些 ask（spend/deploy/external-message 默认 ask） |
| `loop.py` | 端到端 loop 进度汇总；observation 阶段报告 glanced_count vs studied_count |
| `planning.py` / `engine.py` / `service.py` / `snapshot.py` / `persistence.py` | 计划、回合引擎、服务封装、快照序列化、持久化 |

### 3.3 提问的"打断 vs 攒着"决策

```
新问题出现
  ├─ 高成本(HIGH interrupt_cost，如涉钱/不可逆)？ ── 是 ──▶ 立即问
  ├─ style == INTERRUPT？ ───────────────────────── 是 ──▶ 立即问
  ├─ 当前在 DIGESTING？ ──────────────────────────── 是 ──▶ 进队列(攒着)
  └─ 否则(非精读期的必答问题) ─────────────────────────────▶ 立即问

队列 flush 时机：精读结束 / 用户主动问 / (BALANCED) 攒到阈值
```

## 4. 复用 vs 自研

| 层级 | Hermes Agent | Cherry Studio | CyberColleague 自研 |
|------|-------------|---------------|---------------------|
| Agent Loop / 工具 / 网关 / 记忆 | ✅ | — | ❌ |
| 执行层 / 多 Agent / UI | — | ✅（计划复用） | ❌ |
| 信息摄取（两层 intake） | ❌ | ❌ | ✅ |
| 三阶段协作流 + 状态机 | ❌ | ❌ | ✅ |
| 延迟批量提问 + 个性化风格 | ❌ | ❌ | ✅ |
| 执行边界（敏感动作确认） | ❌ | ❌ | ✅ |

## 5. 当前进度（2026-06-01）

- ✅ 阶段 1 两层摄入（`IntakeDepth`）、阶段 2 延迟批量提问（`digestion.py`）、
  阶段 3 执行边界（`execution_boundary.py`）均已落地，测试通过（216 passed）。
- 🔜 问题生成目前是启发式占位（`generate_digestion_questions`），后续接入 LLM。
- 🔜 主动观察者（自动看屏幕/打开的文件，无需用户推送）仍是 future work；
  `loop.py` 的 observation 仍只计 CLI/API 推入的材料。
- 🔜 执行层与 UI 接入 Cherry Studio 尚未开始。

## 6. 语音 / 会议（保留，非当前重点）

`voice/`、`meeting/` 是早期会议场景的产物（Pipecat 桥接、会议状态机、转录、
决策/待办提取），目前保留但不是产品主线。三阶段协作流不依赖它们。
