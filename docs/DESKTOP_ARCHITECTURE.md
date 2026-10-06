# 桌面架构

## 目标

CyberColleague 只有一个面向用户的产品流程：共享桌面画面并语音对话，第一轮摄取与快速补问，第二轮深入阅读与语音确认，第三轮执行、验证与交付。文字是辅助入口，不能代替视频对话验收。模型选择、多 Agent 协作、MCP 和记忆均属于内部实现。

## 运行边界

```text
React 工作台
  ├─ 三阶段查看：摄取、调研、执行（不直接改变真实任务阶段）
  ├─ 共享记忆：目标、约束、事实、问题、来源与分层记忆
  ├─ 信息摄取小窗（整个显示器 + 麦克风状态）
  ├─ 任务对话、问题、执行状态与结果
  └─ 权限与失败恢复
          │ IPC
Electron 主进程
  ├─ CyberColleagueService：桥接任务状态
  ├─ ManagedExecutor：专用后台执行会话
  ├─ MCP/工具权限：文件、终端、桌面等能力
  └─ Data services：Provider、会话、偏好与持久化
          │ JSON-RPC
Python bridge
  ├─ screen/OCR/material context
  ├─ microphone/VAD/STT
  ├─ information checklist/readiness
  └─ shared brain/workflow state
```

## 模型与执行器

- 摄取理解可以使用 Python 侧 OpenAI-compatible 或 Anthropic-compatible 模型适配器。
- 正式任务执行使用应用内一个自动管理的专用 Agent 会话，用户不创建、不选择 Agent。
- Claude Agent SDK 是工具循环运行时。实际模型来自专用会话的 `provider:model`，可为 DeepSeek 的 Anthropic-compatible 端点；日志中的 “Claude Code SDK” 不是模型厂商声明。
- 屏幕只有在模型适配器支持视觉并收到真实图片 payload 时才被标记为“已理解”；处理失败与降级不得冒充理解成功。

## 共享任务大脑

同一个任务在三个工作模式间切换，不通过一次性大 prompt 交接：

1. `quick_intake`：语音分段、屏幕事件、快速摘要、必要问题。
2. `deep_research`：深读文件、交叉验证、风险与决策问题。
3. `execution`：工具调用、产物、验证、修订与交付。

任务状态、证据来源、问题、记忆和工具结果都写回同一持久化会话。新任务必须清除旧任务的动态清单和摄取段，继续任务则显式复用。

工作台直接展示 `project_overview` 的真实计划、研究结论与记忆。文字任务运行时定期刷新上下文，但保留正在进行的对话；切换查看页不会触发模型请求、清空记忆或强制跨阶段。继续调研与执行沿用现有托管会话。停止动作同时取消文字执行器和摄取执行循环，迟到的旧回复不得覆盖新状态。

第一轮就绪后先调用 `intake_research`。桥接器把同一大脑切换到 `deep_research`、深入阅读材料，并由协调器返回一个问题或就绪状态。存在问题时不启动执行器；问题经 TTS 播放后由 VAD/STT 收取真人回答，再以 `answer` 提交给同一研究关口。只有 `ready: true` 才启动 `intake_execute`。失败或未知动作不得当作就绪。

## 权限原则

- 屏幕与麦克风只在用户显式开始后读取。结束第一轮时停止连续收音，但保留共享桌面供后续提问与执行使用；语音问题在播放后单独开启回答收音。用户可随时停止桌面共享，关闭页面时释放全部媒体设备。停止共享不等于取消后台任务，执行有独立停止动作。
- 多显示器摄取读取请求工作台所在的整个显示器；该显示器不可用时停止，不静默改读另一屏。
- 摄像头不属于信息摄取流程。
- 只读且局限于任务工作区的操作可以按白名单自动批准。
- 外部发送、费用、部署、删除、覆盖与其他不可逆操作必须显示授权。
- 执行状态必须区分启动、运行、等待授权、失败与完成，不能用未决 Promise 冒充持续进展。

## 打包

`stage3-app/scripts/build-cybercolleague-bridge.js` 调用根目录打包脚本，把 Python bridge 打进 macOS/Windows 应用。正式安装包不依赖用户预装 Python，也不上传本地 `.env`、任务数据、截图或测试材料。

macOS 启动检查会先严格验证整个应用包的签名。已有本地签名证书的内测机器可设置 `CYBERCOLLEAGUE_LOCAL_SIGN_IDENTITY`，由 `afterSign` 使用同一证书签名并验证；此模式不进行正式发行公证。后续内测构建应保持证书和 bundle ID 不变，避免系统录屏与麦克风授权因签名身份变化而失效。证书与私钥只保存在本机钥匙串，不进入仓库。
