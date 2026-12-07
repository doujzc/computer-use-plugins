# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#   "openjiuwen-computeruse[mcp] @ https://github.com/doujzc/computer-use-plugins/releases/download/runtime-06868a508b85-r1/openjiuwen_computeruse-0.0.1-cp312-cp312-macosx_14_0_arm64.whl#sha256=0f673d12e1ff56c754042e9e69242d5a90dba40da8824206fb9d297b7802b555 ; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "openjiuwen-computeruse[mcp] @ https://github.com/doujzc/computer-use-plugins/releases/download/runtime-06868a508b85-r1/openjiuwen_computeruse-0.0.1-cp312-cp312-win_amd64.whl#sha256=2ad57143bfc13f3b562b19136c5d60e06f6292e6ba1c98303f7259ea31988f3c ; sys_platform == 'win32' and platform_machine == 'AMD64'",
#   "openjiuwen-computeruse-parent @ https://github.com/doujzc/computer-use-plugins/releases/download/desktop-bridge-v0.1.0/openjiuwen_computeruse_parent-0.1.0-py3-none-macosx_14_0_arm64.whl#sha256=8ed0125919b2ce0d56d4f15c4eed12066428a22e0c86b8d91490b73ffb102740 ; sys_platform == 'darwin' and platform_machine == 'arm64'",
# ]
# ///
"""Start the shared openJiuwen MCP server on the user's desktop."""

import os
import platform
import sys


def main():
    machine = platform.machine().lower()
    if sys.platform == "darwin" and machine == "arm64":
        if int(platform.mac_ver()[0].split(".")[0]) < 14:
            sys.exit("openJiuwen Computer Use requires macOS 14 or later.")
        os.environ["COMPUTER_USE_MACOS_DRIVER"] = "parent"
    elif (sys.platform, machine) != ("win32", "amd64"):
        sys.exit(
            "openJiuwen Computer Use requires macOS on Apple Silicon or Windows x64."
        )

    if sys.argv[1:2] == ["local-image-reader"]:
        from host_images import main as run_reader

        return run_reader(sys.argv[2:])

    from computer_use_mcp.server import cli

    cli()


if __name__ == "__main__":
    main()
