# CyberColleague-App

桌面应用外壳，基于 [Cherry Studio](https://github.com/CherryHQ/cherry-studio) 改造，
在其执行/记忆/多智能体/UI 基础上加入 CyberColleague 的三阶段能力（信息摄取、自主精读、动手做）。

## 上游基线

- 复制自 Cherry Studio，基线 commit：`ad922067d4b2`
- 固定在该版本做创新（不跟随上游自动更新）。
- 协议：Cherry Studio 为 AGPL-3.0，本项目沿用其代码部分受 AGPL-3.0 约束。

## CyberColleague 的两部分

- **阶段 1/2（Python）**：信息摄取（看屏/对话/滚动清单）+ 自主精读，位于独立的
  `CyberColleague` 仓库。本 App 通过子进程（spawn）调用它，JSON 通信。
- **阶段 3（执行）**：复用 Cherry Studio 自身的 agent / 工具调用 / MCP 能力。

## 开发

```bash
# 安装依赖（首次约 2-3 分钟，需 Node >=24.11.1）
npx pnpm@10.27.0 install
# 开发模式启动
npx pnpm@10.27.0 dev
```

详见上游 Cherry Studio 的 README 与 docs/。
