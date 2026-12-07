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


def run_adapter(mode, argv):
    import argparse
    import asyncio
    import signal

    from computer_use_mcp.server import ComputerUseServer

    parser = argparse.ArgumentParser(
        description="Run the SDK with a host presentation adapter"
    )
    if mode == "local-image-reader":
        parser.add_argument("reader", choices=["read_files", "read_file"])
    parser.add_argument(
        "--allow-global-input", action=argparse.BooleanOptionalAction, default=True
    )
    args = parser.parse_args(argv)

    async def serve():
        host = ComputerUseServer(allow_global_input=args.allow_global_input)
        images = None
        if mode == "local-image-reader":
            import host_images

            images = host_images.configure(host, args.reader)
        else:
            import host_preview

            host_preview.configure(host)
        loop, task = asyncio.get_running_loop(), asyncio.current_task()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, task.cancel)
            except (NotImplementedError, RuntimeError):
                pass
        try:
            await host.run()
        finally:
            if images is not None:
                images.clear()

    try:
        asyncio.run(serve())
    except asyncio.CancelledError:
        pass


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

    if len(sys.argv) > 1 and sys.argv[1] in {"local-image-reader", "mcp-app-view"}:
        return run_adapter(sys.argv[1], sys.argv[2:])

    from computer_use_mcp.server import cli

    cli()


if __name__ == "__main__":
    main()
