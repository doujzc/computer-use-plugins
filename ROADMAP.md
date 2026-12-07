# 宿主清单与适配顺序

从用户实际启动 Agent 的入口安排适配。同一产品的桌面版、IDE 和 CLI 放在一行，分别验收。各入口的实测平台、截图交付方式和剩余条件见[宿主验收记录](hosts/VERIFICATION.md)。安装包列在[总仓首页](README.md#已发布插件)。

| 当前进度 | 宿主 | 首次交付或核验重点 | 参考入口 |
| --- | --- | --- | --- |
| 已发布 | DeepSeek Harness 普通版 | 安装包包含两个平台的启动器，实测的会话和画中画见[验收记录](hosts/VERIFICATION.md) | [下载普通版](https://github.com/doujzc/dsh-computer-use-openjiuwen/releases/tag/v0.6.0) |
| 已发布 | DeepSeek Harness 开发版（DSH dev） | 从桌面插件界面安装。对话工具、会话变量和画中画是后续插件的功能参照 | [插件与安装说明](https://github.com/doujzc/dsh-computer-use-openjiuwen-dev) |
| 双平台编辑器已加载本地插件，CLI 已发现工具，登录后对话待验 | Cursor | 编辑器可复制本地插件或使用 MCP 安装链接，CLI 可导入项目配置。登录后验收首轮桌面操作，再申请进入 Marketplace | [Cursor 插件](https://cursor.com/changelog/2-5) |
| CLI 与 VS Code 原生对话双平台已验收 | GitHub Copilot | 提供 VS Code 安装链接和 Copilot CLI 安装入口，各自验证本地会话 | [VS Code](https://code.visualstudio.com/api/extension-guides/ai/mcp) · [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) |
| Gateway、节点路由及网页对话均已双平台验收 | OpenClaw | 让 MCP 在用户选定的桌面节点运行，验证 Gateway 发起的操作落在该节点，再通过 ClawHub 分发 | [节点 MCP](https://docs.openclaw.ai/nodes/mcp-and-skills) · [ClawHub](https://docs.openclaw.ai/clawhub/publishing) |
| CLI 与 VS Code 侧栏双平台已验收 | Cline | 复用首个可分发的 MCP 安装包，在 Cline 内验收安装后提交官方市场 | [市场收录申请](https://github.com/cline/mcp-marketplace) |
| CLI 双平台已验收 | Claude Code | 从插件市场安装，在新开的本地会话中使用 MCP | [Claude Code 插件](https://claude.com/resources/articles/claude-code-plugins) |
| CLI、app-server 和原生桌面对话均已双平台验收 | Codex | 发布标明 openJiuwen 来源的插件，在本地会话确认调用了该插件提供的工具 | [Codex 插件](https://developers.openai.com/plugins) |
| 扩展服务双平台已验收，自管版双平台已发现工具，桌面对话待验 | Claude Desktop / Cowork | 个人版安装 `.mcpb` 后需登录。自管版可从平台 ZIP 注册本地连接器，后续用客户端可选的模型验证聊天与 Cowork | [桌面扩展](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop) · [托管连接器](https://claude.com/docs/third-party/claude-desktop/extensions) |
| CLI 与桌面对话双平台已验收 | OpenCode | 提供本地 MCP 启动配置，在终端和桌面客户端分别验收 | [OpenCode MCP](https://opencode.ai/docs/mcp-servers/) |
| 双平台 IDE 均已确认导入 | TRAE | 在总仓提供国内版 MCP 安装按钮，验证从浏览器导入到 IDE 后的首次操作 | [安装链接](https://docs.trae.cn/ide_mcp-server-install-links) |
| CLI 双平台已完成真实对话，桌面待验 | Google Antigravity | 同时规划桌面版和 CLI。个人用户的 Gemini CLI 迁移路径归在本项，另记企业兼容需求 | [Google 迁移公告](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/) · [迁移指南](https://antigravity.google/docs/cli/gcli-migration/) |
| 独立桌面自带引擎、Code Web 画中画双平台已验收 | 腾讯 WorkBuddy | 从办公桌面端的插件界面安装，用实际办公任务验证工具调用 | [WorkBuddy 插件](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Plug-In) |
| CLI 与桌面对话双平台已验收 | Kimi Code | 桌面版和 CLI 共用 MCP 配置，各用一个新会话验证 | [桌面与 CLI 配置](https://www.kimi.com/code/docs/en/kimi-code-desktop/settings-and-extensions.html) |
| CLI 双平台已验收 | Qwen Code | 对照 QwenLM 已提供的桌面操作能力，根据实测差异确定 openJiuwen 版的用途 | [Qwen Code MCP](https://github.com/QwenLM/qwen-code/blob/main/docs/users/features/mcp.md) · [QwenLM 桌面操作项目](https://github.com/QwenLM/open-computer-use) |
| 原生插件双平台已验收安装、启停和卸载，登录后对话待验 | Qoder | CLI 可从平台 ZIP 的插件目录或总仓 Git 市场安装。首次对话需要可用的 Qoder 账号 | [Qoder 插件管理](https://docs.qoder.com/cli/plugins) |
| CLI 双平台已验证截图与点击 | Hermes Agent | 通过本地 stdio 配置接入，在桌面所在的机器上验证任务 | [Hermes MCP](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/mcp.md) |
| 双平台 CLI 已安装，待登录 | Kiro | 以 Power 封装本地 MCP，在 IDE 和 CLI 分别核验 | [Kiro Powers](https://kiro.dev/docs/powers/create/) |
| CLI 双平台已验收 | JetBrains Junie | 先从 Junie CLI 接入，单独记录 JetBrains IDE 入口的兼容结果 | [Junie MCP](https://junie.jetbrains.com.cn/docs/junie-cli-mcp-configuration.html) |
| 网页与 Gateway 对话均已双平台验收 | JiuwenSwarm（WorkSwarm） | 上游 v0.2.8 已提供 `computer_use` 子 Agent。先实测现行版本的安装、桌面操作和可见反馈，按具体缺口决定补指引、适配层或向上游反馈 | [上游发行说明](https://github.com/openJiuwen-ai/jiuwenswarm/releases/tag/v0.2.8) |

首批按表中顺序推进。Cline 的上架申请可在共享安装包就绪后单独办理。后续按真实用户需求、分发渠道和持续维护成本调整。开始适配时在该行链接跟踪 Issue，发布时补安装入口和实测范围，并按[维护方案](MAINTENANCE.md)登记到首页。
