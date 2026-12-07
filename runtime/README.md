# 插件共用的 Computer Use SDK

这个总仓从公共 `develop` 的固定提交构建 macOS Apple Silicon 和 Windows x64 的 SDK。每个版本在 [GitHub Releases](https://github.com/doujzc/computer-use-plugins/releases) 提供两个原生 wheel、一个可选的 macOS 父进程驱动、版本清单和 `SHA256SUMS`。插件固定一个经过验收的清单，按平台取其中的 URL 和 SHA-256。

[下载 `runtime-06868a508b85-r1`](https://github.com/doujzc/computer-use-plugins/releases/tag/runtime-06868a508b85-r1) · [平台文件与校验值](releases/runtime-06868a508b85-r1.json)

## 安装与启动

宿主也可以直接启动随插件固定的 [desktop.py](desktop.py)。有 uv 的机器首次启动会自动准备 CPython 3.12、对应系统的 wheel 和 MCP 依赖。wheel 的 URL 与 SHA-256 固定在脚本里。每个 stdio 连接独占一个 SDK 会话。宿主声明 MCP Apps 能力时，工具会同时提供上游的预览资源。

```sh
uv run --no-config --no-project --script runtime/desktop.py
```

当前构建使用 **CPython 3.12**。macOS 选择 `macosx_14_0_arm64.whl`，Windows 选择 `win_amd64.whl`。在插件自己的 Python 环境安装对应 wheel 并启用 MCP 依赖。下面的文件名应换成实际下载文件。

```sh
python -m pip install "./<wheel文件名>.whl[mcp]"
computer-use-mcp
```

宿主的 stdio MCP 配置使用该环境中 `computer-use-mcp` 的绝对路径，Windows 对应 `Scripts/computer-use-mcp.exe`。Python 依赖在首次安装时由 pip 解析。不同上游提交可能沿用同一 Python 包版本号，建议用 Release 标签给安装环境命名，升级时切换环境。下载文件可按哈希缓存，执行进程和会话由各宿主管理。

### macOS 权限

标准 wheel 包含上游的 `Jiuwen CUA.app`。个人分发构建使用 ad hoc 签名，辅助功能与屏幕录制按实际运行的应用授权。

常规插件的 `desktop.py` 在 macOS 使用父进程驱动。它在自己的 Python 环境安装配套 wheel，并将权限归属留给启动它的宿主。在「系统设置 → 隐私与安全性」为实际启动工具的宿主授予辅助功能与屏幕录制。配套 wheel 由 [package_parent.py](package_parent.py) 从同一共享 Release 的父进程归档重新封装，保留原始驱动、源码布局标记和许可。

需要继承宿主权限时，使用同一 Release 的 wheel 和 `macos-parent-*.tar.gz`。在一个新的、插件独占的目录执行以下命令，第一行创建专用 Python 环境。将两个文件名替换为下载文件的路径。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --target "$PWD/sdk" "./<wheel文件名>.whl[mcp]"
tar -xzf "./<父进程驱动文件名>.tar.gz" -C "$PWD/sdk"
PYTHONPATH="$PWD/sdk" COMPUTER_USE_MACOS_DRIVER=parent .venv/bin/python -m computer_use_mcp.server
```

宿主用自己的 Python 启动时，在 MCP 进程设置同样的两个环境变量。配套归档包含上游直接运行的驱动、源码布局标记及许可文件。DSH 自带 Python 所需的启动器继续由 DSH 插件提供。

## 维护者发布步骤

1. 从 [公共 develop](https://github.com/openJiuwen-ai/computer-use/tree/develop) 取得完整提交号，用它触发 [Build shared SDK](https://github.com/doujzc/computer-use-plugins/actions/workflows/shared-sdk.yml)。两个原生运行器分别构建 wheel，在全新环境安装并校验依赖、加载 Rust 扩展、协商原生协议，并通过真实 stdio MCP 枚举应用、复用变量及重置。macOS 还以父进程驱动再验一次。
2. 将同一次成功运行的 `shared-sdk-macos-arm64` 和 `shared-sdk-windows-x64` 下载到同一个空目录。用下面的命令生成锁定清单与校验文件。同一上游提交重新打包时递增 `--revision`。
3. 将生成的 `runtime-*.json` 提交到本仓的 `runtime/releases/`，以清单中的 tag 在这个提交建立 Release。上传两份 wheel、父进程归档、清单和 `SHA256SUMS`。核对远端附件的 SHA-256 后发布。每个插件自行选择升级时机。

```sh
python3.12 runtime/manifest.py <附件目录> --commit <完整上游提交> --revision 1 --run-id <Actions运行编号>
```
