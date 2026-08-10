# 共享任务大脑

共享任务大脑是信息摄取、深入研究和执行验证之间唯一的状态源。

## 状态内容

- 目标、范围、交付物与当前阶段；
- 用户口述、屏幕、文件和外部研究形成的事实与来源；
- 未知、部分确认、冲突与已确认的动态信息项；
- 阻塞问题、用户答案、风险授权和停止条件；
- 执行步骤、工具结果、验证证据、返工原因与最终交付；
- 可恢复的工作记忆、项目记忆和长期偏好。

## 不变量

1. 新任务不会继承旧任务的目标、清单或语音段。
2. 看到当前屏幕不等于读完文件；结论必须标记来源与置信度。
3. 已处理、已转写、已理解和已验证是四种不同状态。
4. 简单且可逆的明确任务无需为了填满模板而追问。
5. 高风险任务在模型不可用时不能自动达到 95% 准备度。
6. 阶段三读取完整任务大脑，不把“好的，开始执行”当作新目标。
7. 只有验证通过的结果可以进入交付状态。

## 实现位置

- Python：`cybercolleague/workflow/brain.py`、`session.py`、`information_checklist.py`、`live_session.py`。
- 持久化 bridge：`cybercolleague/bridge.py`、`bridge_state.py`。
- Electron 协调：`stage3-app/src/main/services/CyberColleagueService.ts`。
- 内部 MCP：`stage3-app/src/main/mcpServers/cybercolleague.ts`。
- 执行器：`stage3-app/src/main/services/cybercolleague/ManagedExecutor.ts`。
