# Computer Use Plugins

这里收录我为不同 Agent 维护的 openJiuwen Computer Use 插件。各插件独立发布。[上游 SDK](https://github.com/openJiuwen-ai/computer-use)

[宿主清单与适配顺序](ROADMAP.md) · [维护与发布方案](MAINTENANCE.md) · [提出适配建议或跨插件问题](https://github.com/doujzc/computer-use-plugins/issues)

常规插件的安装包自带 uv，初次运行会下载已锁定的 SDK。各宿主的安装入口和实测范围分别登记。[安装说明](hosts/README.md) · [真实宿主验收](hosts/VERIFICATION.md)

各宿主插件的常规功能以 DSH 的对话操作和画中画为准。开发者可以从[共享 SDK](runtime/README.md)取得预构建的 macOS 和 Windows 驱动及 MCP 服务。具体范围见[维护方案](MAINTENANCE.md#后续插件的功能范围)。

## 已发布插件

| Agent | 支持平台 | 功能 | 使用与反馈 |
| --- | --- | --- | --- |
| [DeepSeek Harness · openJiuwen Computer Use](https://github.com/doujzc/dsh-computer-use-openjiuwen) | macOS Apple Silicon、Windows x64 | 对话操作、同会话变量和可拖动缩放的画中画 | [下载普通版](https://github.com/doujzc/dsh-computer-use-openjiuwen/releases/tag/v0.6.0) · [验收范围](hosts/VERIFICATION.md) |
| [多宿主安装包 0.1.2](https://github.com/doujzc/computer-use-plugins/releases/tag/desktop-plugins-v0.1.2) | macOS 14+（Apple Silicon）、Windows x64 | 包含各宿主的插件清单、独立安装配置及 Claude Desktop 扩展 | [安装说明](hosts/README.md) · [逐宿主实测与已知限制](hosts/VERIFICATION.md) |
| [DeepSeek Harness · openJiuwen Computer Use-dev](https://github.com/doujzc/dsh-computer-use-openjiuwen-dev) | macOS 14+（Apple Silicon）、Windows（x64） | 对话桌面操作与画中画。开发版另带 SDK 切换、诊断和操作监控台 | [安装说明](https://github.com/doujzc/dsh-computer-use-openjiuwen-dev#安装) · [下载开发版](https://github.com/doujzc/dsh-computer-use-openjiuwen-dev/releases/latest) · [反馈问题](https://github.com/doujzc/dsh-computer-use-openjiuwen-dev/issues) |
