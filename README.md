# Computer Use Plugins

这里收录我为不同 Agent 维护的 openJiuwen Computer Use 插件。在对话中，Agent 可以通过 `computer_use` 读取本机窗口、查看截图、点击控件和输入文字。[上游 SDK](https://github.com/openJiuwen-ai/computer-use)

## 已发布插件

支持 macOS 14 及以上版本（Apple Silicon）和 Windows x64。安装包自带 uv，首次准备 SDK 时会联网下载锁定的版本。

| 安装包 | 怎样安装 | 下载 |
| --- | --- | --- |
| DeepSeek Harness（DSH）普通版 0.6.0 · 正式版 | 在 DSH 插件管理中导入 `.tgz`，启用后打开新对话。 | [下载普通版](https://github.com/doujzc/dsh-computer-use-openjiuwen/releases/download/v0.6.0/dsh-openjiuwen-computer-use-0.6.0.tgz) · [插件仓库](https://github.com/doujzc/dsh-computer-use-openjiuwen) |
| 多宿主安装包 0.1.5 · 预发布版 | 解压对应平台的 ZIP。macOS 运行 `Install.command`，Windows 运行 `Install.cmd`，再按宿主说明添加插件或 MCP 配置。 | [macOS ZIP](https://github.com/doujzc/computer-use-plugins/releases/download/desktop-plugins-v0.1.5/openjiuwen-desktop-macos-arm64-0.1.5.zip) · [Windows ZIP](https://github.com/doujzc/computer-use-plugins/releases/download/desktop-plugins-v0.1.5/openjiuwen-desktop-windows-x64-0.1.5.zip) · [发行说明与校验值](https://github.com/doujzc/computer-use-plugins/releases/tag/desktop-plugins-v0.1.5) |
| DSH 开发版（`-dev`）0.5.2 | 同样从 DSH 插件管理导入。Debug 栏提供 SDK 源码安装、版本切换、权限诊断和操作监控台。 | [下载开发版](https://github.com/doujzc/dsh-computer-use-openjiuwen-dev/releases/download/v0.5.2/dsh-openjiuwen-computer-use-dev-0.5.2.tgz) · [开发版仓库](https://github.com/doujzc/dsh-computer-use-openjiuwen-dev) |

安装说明列出了每个宿主的命令、配置文件和首次授权步骤。[按宿主查看安装说明](hosts/README.md)

## 已通过双平台验收的宿主

截至 2026-12-08，**14 个宿主**各有至少一个入口在 Mac 和 Windows 上走通了同一项任务。本地测试模型通过实际宿主取得截图、点击目标，再向指定输入框写入标记并读回。28 组验收中，目标输入框都只写入一次，相邻和同名的对照输入框均保持原值。[逐宿主验收记录](hosts/VERIFICATION.md#同名输入框的写入验收)

| 宿主 | 已验证的入口 |
| --- | --- |
| DeepSeek Harness（DSH） | 普通版对话。Web 对话会自动显示画中画，可拖动、缩放、关闭和重开。 |
| Codex | 桌面应用、CLI 和 app-server |
| GitHub Copilot | VS Code 的 Agent 对话和 Copilot CLI |
| Cline | VS Code 侧栏和 CLI |
| OpenCode | 桌面应用和 CLI |
| Kimi Code | 桌面应用和 CLI |
| Google Antigravity | CLI |
| Claude Code | CLI |
| JetBrains Junie | CLI |
| Qwen Code | CLI |
| Hermes Agent | CLI 对话通过本机 Gateway 操作桌面 |
| 腾讯 WorkBuddy | 内置 Agent 和 Code Web。Code Web 可从「放大预览」打开画中画，支持拖动、关闭和重开。[各平台的预览效果](hosts/README.md#在哪里看到画中画) |
| JiuwenSwarm / WorkSwarm | 网页对话和 Gateway |
| OpenClaw | Gateway 和 Web 控制界面中的对话，可指定桌面节点 |

**暂缓验收的 5 个宿主**为 Cursor、TRAE 中国版、Qoder、Kiro 和 Claude Desktop / Cowork。现有安装包已提供相应的安装入口，登录或配置模型后的端到端对话仍待验证。[已验证的安装步骤与待验范围](hosts/VERIFICATION.md#安装协议与待验入口)

## 已知限制

- **Windows 上的 Codex 桌面版**首次启动时，界面有时已列出插件，模型在首轮对话中仍找不到工具。[首次启动对照](https://github.com/doujzc/computer-use-plugins/actions/runs/47927108033/job/147005308959)
- **同一台 Mac 上的多个 OpenClaw 桌面节点**交替截图时，第二个节点可能超时。使用单个桌面节点可避开这一场景。[节点配置与截图说明](hosts/README.md)

[共享 SDK 与构建产物](runtime/README.md) · [适配路线图](ROADMAP.md) · [维护与发布方案](MAINTENANCE.md) · [反馈问题或建议新宿主](https://github.com/doujzc/computer-use-plugins/issues)
