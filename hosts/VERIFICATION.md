# 宿主验收记录

共享 SDK 固定在上游 `06868a508b8528948a3ef4127c53a8c6aa34a572`。下列对话测试从宿主实际安装的工具发起，使用本机确定性的模型端点发出调用并检查宿主返回给模型的内容。测试不衡量商用模型理解自然语言的能力。单独列出的配置检查只说明安装入口可用。

## 已经过宿主执行的操作

macOS 用独立测试窗口记录 mouseDown 和 mouseUp，并检查相邻控件、同进程另一窗口和用户前台。Windows 用 Windows Forms 的目标、相邻按钮和同名对照窗口分别计数。下表的「一次点击」均通过实际接收者检查。字节数是其中一次验收的截图大小。

| 入口 | macOS Apple Silicon | Windows x64 | 画中画或限制 |
| --- | --- | --- | --- |
| DSH 普通版 0.6.0，DSH 0.2.2-rc.5 | 真实 DSH 会话的四次工具调用通过。模型复用变量、收到 8,794 字节 WebP，并一次点击目标 | 从发布包启动同版 DSH 的真实会话，模型收到 2,983 字节 PNG，目标一次、两处对照为零。[Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47847689079/job/146727747762) | 从发布包启动的 DSH Web 对话展示了 300 × 222 的测试窗口。拖动、放大、关闭、重新显示和回合结束收起均通过。Windows Web 界面的实际浮窗另验。[发行与验收](https://github.com/doujzc/dsh-computer-use-openjiuwen/releases/tag/v0.6.0) |
| Claude Code 2.1.337 | 从新配置安装，模型收到 7,549 字节 PNG，一次点击目标，变量复用 | 真实 CLI 对话收到 PNG，一次点击目标，两个对照计数为零 | CLI 不显示浮窗。[Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47832503213/job/146674759118) |
| GitHub Copilot CLI 1.0.121 | 真实 CLI 对话收到 7,107 字节 PNG，一次点击目标，变量复用 | 真实 CLI 对话收到 PNG，一次点击目标，两个对照计数为零 | 自带密钥且模型支持视觉时，设置 `COPILOT_PROVIDER_VISION=true`。未设置时，CLI 会把图片替换成文字说明。[Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47832503213/job/146674759415) |
| OpenCode CLI 1.19.6 | 真实 CLI 对话收到 7,129 字节 PNG，一次点击目标，变量复用 | 真实 CLI 对话收到 2,975 字节 PNG，一次点击目标，两个对照计数为零 | 自定义模型配置的 `modalities.input` 需声明 `image`。桌面客户端另验。[Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47832503213/job/146674759191) |
| Kimi Code CLI 2.9.1 | 真实 CLI 从独立的 `KIMI_CODE_HOME/mcp.json` 加载工具，模型收到 7,047 字节 PNG，一次点击目标，变量复用 | 真实 Windows 会话收到截图，一次点击目标，两个对照保持零次 | [Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47835808354/job/146686296148)。使用声明了图像输入的模型。Kimi Code 桌面版另验。[会话测试](../tests/chat_host.py) |
| WorkBuddy 5.11.3 自带执行引擎 CodeBuddy 2.176.0 | 用应用自带的引擎加载安装包配置，模型收到 7,394 字节 PNG，一次点击目标，变量复用 | 待验 | 测试显式让引擎在第一轮加载 MCP。桌面聊天界面的工具发现与预览另验。[会话测试](../tests/chat_host.py) |
| Codex app-server 0.174.0 / 0.174.0-alpha.17 | 从全新市场安装。按插件 ID 定位服务，取得真实 PNG，一次点击目标。重置 A 后 B 的变量仍可用 | 0.174.0 从安装后的市场加载服务，收到 3,019 字节 PNG，目标一次触发，两个对照为零，重置后第二个会话继续使用变量 | [Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47835808354/job/146686296055)。Codex 桌面的预览另验。[会话和隔离测试](../tests/codex_host.py) |
| JetBrains Junie CLI 26.11.4 (4231.3) | 通过宿主的本地模型与 MCP 配置，在真实对话里取得 5,246 字节 PNG，复用变量，一次点击目标，保持前台 | 相同版本通过 Windows 原生对话。模型收到 2,963 字节 PNG，一次点中目标 | [Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47840806857/job/146703652500)。IDE 的入口另验。 |
| OpenClaw 2026.12.4 Gateway → 桌面节点 | 两个独立配对节点通过路由和重置验收，目标窗口返回 7,379 字节 PNG，一次点中目标，保持前台 | 两个独立配对节点各自返回自己的 SDK 标记和桌面目录。重置 A 后 B 的变量仍在；A 的真实窗口返回 2,988 字节 PNG，目标按钮一次，两处对照均为零 | 每次测试的两个逻辑节点运行在同一台验收机；跨物理设备和聊天 UI 另验。[节点作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47839389570/job/146698754317) |
| Qwen Code CLI 0.29.5 | 正式扩展安装后，从宿主的工具检索和调用入口发起操作，模型收到 7,110 字节 PNG，一次点击目标，变量复用 | 0.1.1 安装后的真实对话完成截图与单击，两个对照为零 | [Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47838306637/job/146695050911)。ZIP 0.1.1 为扩展自带启动器。0.1.0 的绝对命令路径导致此宿主跳过服务器。 |
| JiuwenSwarm / WorkSwarm 0.2.8 | 0.1.2 专用配置。从应用自带的 Agent 与 Gateway 发起真实对话，`read_file` 返回 5,721 字节 PNG，复用变量，一次点中目标，前台保持 | 待验 | 在 300 × 222 的窗口对照中，文件读取器重新编码、保留宽高。一次独立运行发生 SDK 只读捕获超时，重开会话后通过。 |
| Cline CLI 3.0.76 | 0.1.2 专用配置。`read_files` 交给模型的 7,217 字节 PNG 与 SDK 输出逐字节相同，一次点击正确目标，前台保持 | 待验 | 原配置的 OpenAI-compatible 与 Anthropic 两条路线都把 MCP 图像序列化为文本。[文件回执验收](../tests/host_image_files.py) |
| Hermes Agent 0.23.6 | 正式 CLI 对话通过应用枚举和变量复用；启动的 SDK 实测辅助功能和屏幕录制均为未授权，点击前停止 | 模型收到 2,988 字节 PNG，一次点中正确按钮，两个对照为零。此轮在会话结束后删除临时启动器时失败，作业状态为失败 | 自定义视觉模型须声明支持图像，使用原生图像输入。[Windows 记录](https://github.com/doujzc/computer-use-plugins/actions/runs/47847688748/job/146727745525) |
| GitHub Copilot 的 VS Code 1.148.0 工具入口 | 独立配置通过 `--add-mcp` 安装。从真实扩展宿主的 `vscode.lm.invokeTool` 确认了服务专属标记、应用枚举与变量复用。由该宿主启动的 SDK 实测辅助功能与屏幕录制均为未授权；窗口无标题，测试在点击前停止 | 同一入口收到 2,975 字节 PNG，目标按钮一次，两个对照均为零 | 聊天面板呈现另验。[Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47841972789/job/146707716981) |

## 安装、协议与待验入口

- macOS 与 Windows 原生 SDK 通过两个独立 MCP 客户端测试。两条连接的变量独立，重置其中一条后另一条可继续使用。公开 macOS 包使用可继承宿主权限的驱动。Windows 另行通过了原生窗口截图与目标按钮的单击测试。[独立连接](https://github.com/doujzc/computer-use-plugins/actions/runs/47824823965) · [真实窗口](https://github.com/doujzc/computer-use-plugins/actions/runs/47826949331)
- MCP Apps 测试分别使用支持和未声明 UI 能力的客户端。前者收到预览资源，后者只收到工具。在 Chrome 加载实际发行版预览资源后，点击放大，三种模拟宿主分别产生零条模式请求、`fullscreen`、`pip`。真实宿主的浮窗另行登记。[协议测试](../tests/stdio.py) · [浏览器显示模式测试](../tests/preview_modes.py)
- Cursor CLI 在 Windows 从新工作区的 `.cursor/mcp.json` 读取正式配置。执行 `agent mcp enable openjiuwen-computer-use` 后，宿主实际连接到服务器并列出了 `computer_use` 和 `computer_use_reset`。完整对话与编辑器界面另验。[Windows 作业](https://github.com/doujzc/computer-use-plugins/actions/runs/47852483407/job/146744552911)
- Google Antigravity CLI 1.5.25 通过本地包验证。实际安装命令报告 1 个 MCP 服务，插件列表显示已启用。首次对话要求 Google 登录。Qoder CLI 1.1.107 也已从本地项目注册并回读该服务。新用户配置的对话明确返回「Not logged in」。
- Kiro CLI 3.8.2 在独立配置中通过 `kiro-cli powers install <插件目录>` 安装，已回读缓存里的插件和 MCP 配置。新对话在登录前停止。
- Claude Desktop / Cowork 的 `.mcpb` 已经用官方打包工具验证和解包。Claude 桌面聊天、Cowork、Cursor 编辑器、TRAE 及表中注明的桌面 UI 仍须分别验收。[宿主安装说明](README.md)

WorkSwarm v0.2.8 使用的 AgentCore 默认将 MCP 图像转为长度说明。它通过每个服务的 `include_image_content` 选择是否保留图像。WorkSwarm 创建自定义服务时只转交明确列出的字段，其中缺少这个选项。实测打开 `react.enable_read_image_multimodal` 仍收到长度说明。[AgentCore 图像处理](https://github.com/openJiuwen-ai/agent-core/blob/2e77c1af1b2d284a5a02cbac070397048bc5678f/openjiuwen/core/foundation/tool/mcp/base.py#L59) · [WorkSwarm 服务配置](https://github.com/openJiuwen-ai/jiuwenswarm/blob/v0.2.8/jiuwenswarm/common/mcp_config.py#L133)
