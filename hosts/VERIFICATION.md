# 宿主验收记录

共享 SDK 固定 `06868a508b8528948a3ef4127c53a8c6aa34a572`。原生驱动、MCP 协商、宿主实际分发、画中画显示分别记录。下表的宿主安装说明与发行就绪程度分开维护。

| 入口 | 已取得的证据 | 仍需验收 |
| --- | --- | --- |
| Codex CLI / app-server（macOS arm64，0.174.0-alpha.17） | 新配置安装市场和插件，从插件提供方调用工具。取得目标窗口 PNG，目标只收到一对 down/up，相邻和同进程对照控件保持零次，前台保持原值。两段对话分别保留变量，重置第一段后第二段仍可复用。[可复现实验](../tests/codex_host.py) | Codex 桌面对话画中画、Windows 宿主 |
| Claude Code（macOS arm64，2.1.337） | 官方 CLI 验证插件清单并在独立用户配置完成市场安装 | 宿主内真实桌面操作、会话行为 |
| GitHub Copilot CLI（macOS arm64，1.0.121） | 独立配置安装市场；`copilot mcp list` 在 Plugin servers 下识别本插件，可与内置 Computer Use 区分 | 宿主内真实桌面操作、会话行为 |
| 通用 stdio（原生 macOS arm64、Windows x64） | 枚举桌面应用、复用变量、重置连接 A 后 B 的变量可用。有 MCP Apps 能力时提供预览资源，普通客户端只收到工具。[双系统运行](https://github.com/doujzc/computer-use-plugins/actions/runs/47824823965) | 各宿主 UI 和会话生命周期单独验收 |
| 其余入口 | 已提供的具体配置与包见[安装表](README.md) | 分宿主记录实际安装、目标和对照窗口、会话以及支持的预览行为 |
