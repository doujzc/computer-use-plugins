# 从宿主安装 Computer Use

发行包支持 macOS 14 及以上的 Apple Silicon 和 Windows x64。下载对应系统的 ZIP 并完整解压。macOS 打开 `Install.command`，Windows 打开 `Install.cmd`。安装器自带 uv，首次联网准备 Python 和锁定的共享 SDK，并打开带有安装按钮的本地页面。macOS 在「系统设置 → 隐私与安全性」为启动工具的宿主授权辅助功能与屏幕录制。[下载发行包](https://github.com/doujzc/computer-use-plugins/releases/tag/desktop-plugins-v0.1.5)

安装器输出本机的 `marketplace` 和 `config` 两个目录。配置中的绝对路径指向已经就绪的运行时。将下面的配置项合并到宿主已有配置，保留其他服务。

| 宿主 | 安装入口 |
| --- | --- |
| Codex | 执行 `codex plugin marketplace add "<marketplace目录>"`，再执行 `codex plugin add openjiuwen-computer-use@desktop-plugins`。在桌面版新对话里输入 `@openjiuwen` 并选择 **openJiuwen Computer Use**。[官方文档](https://developers.openai.com/codex/plugins/) |
| Claude Code | 执行 `claude plugin marketplace add "<marketplace目录>"`，再执行 `claude plugin install openjiuwen-computer-use@desktop-plugins`。在已信任的工作区启动会话。[官方文档](https://code.claude.com/docs/en/plugins/manifest-reference) |
| Copilot CLI | 执行 `copilot plugin marketplace add "<marketplace目录>"` 和 `copilot plugin install openjiuwen-computer-use@desktop-plugins`，用 `copilot mcp list` 核对来源为 Plugin。[官方文档](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) |
| GitHub Copilot in VS Code | 点击安装页的 VS Code，确认服务器后在本地窗口的 Chat 工具列表中启用。手工配置使用 `vscode.json`。[官方文档](https://code.visualstudio.com/api/extension-guides/ai/mcp) |
| Cursor | 点击安装页的 **Cursor**，在编辑器确认安装并启用服务。CLI 用户也可将安装器生成的 `config/mcp.json` 中的服务合并到项目的 `.cursor/mcp.json`，运行 `agent mcp enable openjiuwen-computer-use`，再用 `agent mcp list-tools openjiuwen-computer-use` 核对工具名。[双平台验收](VERIFICATION.md#安装协议与待验入口) |
| Google Antigravity | 执行 `agy plugin install "<marketplace目录>/plugins/openjiuwen-computer-use"`，在新会话的 `/mcp` 或桌面 Customizations 确认工具。CLI 可在 `modelProvider` 为 `gemini` 时通过 `GOOGLE_GEMINI_BASE_URL` 指向自选的 Gemini 兼容端点。IDE 也可将标准 `mcp.json` 的服务项导入 MCP 配置。[官方文档](https://antigravity.google/docs/build-plugins/) |
| Claude Desktop / Cowork，使用 Claude 账号登录 | 在 Settings → Desktop app，点击 Extensions 旁的 Manage。打开 Advanced settings → Install Extension…，选择发行页的 `.mcpb`。旧版从 Settings → Extensions 进入。它使用宿主管理的 uv。[桌面扩展安装](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop) |
| Claude Desktop / Cowork，使用自管推理网关 | 安装对应系统的 ZIP。若管理员允许本地服务，在 Settings → Developer → Edit Config 中合并安装器生成的 `config/mcp.json`；开启桌面扩展的设备从 Settings → Desktop app → Manage → Local MCP servers 进入。管理员统一配置时，在 Connectors 增加名为 `openjiuwen-computer-use` 的 **Local command (stdio)**，从同一文件复制 `command` 和每个 `args` 项，重启应用。[本地服务与托管连接器](https://claude.com/docs/third-party/claude-desktop/extensions) |
| OpenCode | 将 `opencode.json` 的 `mcp` 项合并到本地项目或用户配置，执行 `opencode mcp list`。桌面应用打开同一个项目。[官方文档](https://opencode.ai/docs/mcp-servers/) |
| Cline | 在 MCP Servers 的配置页打开 `cline_mcp_settings.json`，加入 `config/cline.json` 中的服务。截图回执提供路径，Agent 用宿主的 `read_files` 读取原图。[官方文档](https://docs.cline.bot/mcp/configuring-mcp-servers) |
| TRAE 中国版 | 点击安装页的 TRAE 中国版，在 MCP 面板确认导入。在本地任务中选择内置 **Agent** 即可使用。使用自定义智能体时，在其「工具 → MCP」中勾选 `openjiuwen-computer-use` 和 `computer_use`。[安装链接](https://docs.trae.cn/ide_mcp-server-install-links) · [智能体的工具配置](https://docs.trae.cn/ide_use-mcp-servers-in-agents) |
| WorkBuddy | 在本地工作环境的 MCP 设置导入 `config/mcp.json` 的服务。已配置同名桌面工具时，核对提供方为 `openjiuwen-computer-use`。[官方文档](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Plug-In) |
| WorkBuddy Code Web | 把 `config/workbuddy-web.json` 中的服务合并到此宿主的 MCP 配置，启动 `codebuddy --serve` 并打开 Web 对话。操作应用后，在窗口预览选择「放大预览」打开画中画，通过外层「关闭」收起。实时帧暂不可用时，预览会标注「本次操作截图」。[宿主界面能力](https://www.workbuddy.ai/docs/zh/cli/mcp-apps) |
| Kimi Code | 将 `config/mcp.json` 的服务合并到 `~/.kimi-code/mcp.json`，或放到项目的 `.kimi-code/mcp.json`。CLI 和桌面版分别打开新会话。[官方文档](https://www.kimi.com/code/docs/en/kimi-code-desktop/settings-and-extensions.html) |
| Qwen Code | 从 `marketplace/plugins/openjiuwen-computer-use` 安装本地扩展，该目录内的 `mcp.json` 提供 MCP 和随包启动器。也可将 `config/mcp.json` 的服务加入 settings.json。[官方文档](https://github.com/QwenLM/qwen-code/blob/main/docs/users/extension/getting-started-extensions.md) |
| Qoder CLI | 执行 `qoder plugins install "<marketplace目录>/plugins/openjiuwen-computer-use"`，再用 `qoder plugins list --json` 确认插件已启用。只在当前项目使用时，安装命令末尾加 `--scope project`。[Qoder 插件管理](https://docs.qoder.com/cli/plugins) |
| Hermes Agent | 将 `hermes.yaml` 的 `mcp_servers` 项合并到本机 Hermes 配置。自定义视觉模型启用 `model.supports_vision: true` 和 `agent.image_input_mode: native`。macOS 新配置可从已获辅助功能和屏幕录制权限的终端运行 `hermes gateway run`，保持它运行，再在另一终端启动 `hermes chat`。[官方文档](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/mcp.md) |
| Kiro | CLI 执行 `kiro-cli powers install "<marketplace目录>/plugins/openjiuwen-computer-use"`。IDE 从 Powers 导入同一目录。该目录包含 Agent Plugins 清单、激活关键词和 MCP 配置。[官方文档](https://kiro.dev/docs/powers/create/) |
| JetBrains Junie | 将标准 `mcp.json` 的服务并入用户或项目的 `.junie/mcp/mcp.json`。在 CLI 和 IDE 中分别启用。[官方文档](https://junie.jetbrains.com.cn/docs/junie-cli-mcp-configuration.html) |
| OpenClaw | 在**目标桌面节点**安装 ZIP，将 `openclaw-node.json` 的 `nodeHost.mcp.servers` 项加入该节点的 `openclaw.json`，重新连接节点。多个节点提供同名工具时，按工具说明末尾的节点显示名选择目标桌面。一台 Mac 配一个桌面节点即可。同机两个节点交替截图时可能超时。在 Web 聊天中可指名节点，请 Agent 读取或操作那台电脑。[官方文档](https://docs.openclaw.ai/nodes/mcp-and-skills) |
| JiuwenSwarm / WorkSwarm | 网页对话在「扩展 → 我的 → 连接器 → 创建 → 配置连接器」粘贴安装目录下 `config/workswarm.json` 的完整内容，提交后回到任务，在输入框「＋ → 扩展 → 连接器」打开 `openjiuwen-computer-use`。若条目右侧显示连接按钮，点击后即可打开对话开关。直接通过 Gateway 接入时，把 `jiuwenswarm.yaml` 的 `mcp.servers` 项合并到 `config/config.yaml`。视觉模型需要在该文件启用 `react.enable_read_image_multimodal: true`；Agent 通过 `read_file` 获取截图。[宿主 MCP 配置](https://github.com/openJiuwen-ai/jiuwenswarm/blob/v0.2.10/docs/en/MCPConfiguration.md) |
| DSH | 从普通版发行页下载 `.tgz`，在 DSH 的插件管理中安装并打开新对话。开发版和普通版在同一配置中选择一个提供工具。[DSH 普通版 0.6.0](https://github.com/doujzc/dsh-computer-use-openjiuwen/releases/tag/v0.6.0) |

已安装 uv 的用户可在支持 Git 市场的宿主把上表的本地 marketplace 目录替换为 `doujzc/computer-use-plugins`。Git 版本使用固定提交的启动脚本。首次获取 SDK 需要联网。

Cursor 编辑器也能直接加载发行包里的本地插件。把安装目录中 `marketplace/plugins/openjiuwen-computer-use` 整个文件夹复制到 macOS 的 `~/.cursor/plugins/local/` 或 Windows 的 `%USERPROFILE%\.cursor\plugins\local\`，保留隐藏文件。重启编辑器或运行 **Developer: Reload Window**，在 **Customize** 中查看服务。企业账户需管理员启用 **Allow local plugin imports**。[官方本地插件说明](https://docs.grok.com/build/agents-window/plugins#test-plugins-locally)

Claude Desktop 自管网关需要提供实际可调用的 Claude 模型路由。如果连接器已有工具、提交任务却提示没有可用模型，在 Help → Troubleshooting → Generate Diagnostic Report 选择 **Export to file**。`managed-config.txt` 会列出被移除的模型及原因，`model-selection.txt` 中的 `Models offered` 是客户端实际提供的模型数。[官方排查说明](https://claude.com/docs/third-party/claude-desktop/installation#troubleshooting) · [网关要求](https://claude.com/docs/third-party/claude-desktop/gateway)

Qoder 用户也可以直接从总仓安装。先执行 `qoder plugins marketplace add https://github.com/doujzc/computer-use-plugins.git`，再执行 `qoder plugins install openjiuwen-computer-use@desktop-plugins`。已有手工 MCP 配置的用户可用 `qoder mcp get openjiuwen-computer-use --scope project --json` 核对该条目的启动命令。[Qoder MCP 配置](https://docs.qoder.com/cli/mcp-servers)

Codex 的一次性脚本若要求新安装的工具在首轮可见，可使用 `codex exec -c mcp_optional_startup_grace_ms=0 …`。这次调用会按各服务的启动超时等待工具目录。交互式会话在宿主中确认操作；无人值守运行使用为该任务配置的工具许可。[Codex MCP 配置](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

工具名为 `computer_use`，有些宿主会在工具名前加服务名。先让 Agent 读取一个已经打开的应用，再让它在同一会话使用刚才的应用对象。同一条 MCP 连接可以复用变量，各宿主对对话和连接的对应关系分别实测。[各入口的核验进度](VERIFICATION.md)

OpenClaw 2026.12.4 按节点和服务复用 MCP 连接。测试中，网页对话创建的变量也能通过同一节点的后续调用读取，重置另一节点后它仍在。使用同一个桌面节点的对话共享这份变量状态。[节点的会话管理](https://github.com/openclaw/openclaw/blob/v2026.12.4/src/node-host/mcp.ts#L219)

## 在哪里看到画中画

| 入口 | 使用方式 |
| --- | --- |
| DSH 普通版的 Web 对话 | 对话中操作应用时显示浮窗，可以拖动、缩放、关闭和重新打开。 |
| WorkBuddy Code Web | 在预览里点击「放大预览」，拖动标题可移动，关闭后可重开。2.190.0 的窗框实测为 360 × 280。macOS 显示实时画面，Windows 实测在实时帧不可用时显示「本次操作截图」。 |
| WorkSwarm Web | 截图随当前操作在对话中查看。 |
| VS Code | 宿主提供内嵌和全屏显示模式。 |
| Claude Desktop | 宿主文档列出对话内嵌、侧栏和全屏三种位置。侧栏和全屏都使用 `fullscreen` 模式。插件画中画在该宿主没有实测通过记录。[Claude 的显示模式](https://claude.com/docs/connectors/building/mcp-apps/display-modes) |
| OpenClaw Web 的桌面节点 | 截图经节点工具交给模型。2026.12.4 的节点工具目录只传递调用信息，当前对话使用工具回执。 |
| 纯 CLI | 工具通过回执提供观察和截图。 |

Codex 桌面版通过本地模型网关完成了截图与点击。在实测的 Mac 版本，展开操作记录可查看回执，宿主未打开插件画中画。各项按宿主、版本和平台登记。[画中画与桌面对话的实测记录](VERIFICATION.md)

Cline 和 WorkSwarm 的专用配置会在本机临时目录保存当前连接最近八次带图回执。重置连接或正常退出时清理。每张截图保留自己的窗口说明和像素尺寸。WorkSwarm 的文件读取器可能缩小大图，读图所得坐标须按回执的宽高换回原图位置。

## 卸载和重装

先在宿主移除该插件或 MCP 条目，结束相关会话。安装目录按版本独立保存，可以删除该版本目录，或在原宿主重新选择另一个已安装版本的 marketplace。安装目录位于 macOS 的 `~/Library/Application Support/openJiuwen/Desktop Plugins/` 或 Windows 的 `%LOCALAPPDATA%\openJiuwen\Desktop Plugins\`。
