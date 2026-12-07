"""Verify the released stdio connector in a fresh Windows Claude Desktop gateway profile."""

import argparse
import asyncio
import json
import os
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path

from model_endpoint import Model
from windows_window import check as check_window

PROMPT = "Use openJiuwen computer use on the designated verification window."


def connector_policy(config, gateway):
    (name,) = config["mcpServers"]
    server = {
        "name": name,
        "transport": "stdio",
        **config["mcpServers"][name],
        "toolPolicy": {"computer_use": "allow"},
    }
    model_entry = {"name": "desktop-test", "labelOverride": "Local integration fixture"}
    if os.environ.get("CU_TEST_CLAUDE_MODEL_PROFILE") == "sonnet-contract":
        # Model IDs stay on the test gateway. Only the native picker's API profile changes.
        model_entry["behavesAs"] = "claude-sonnet-5"
        print("Loopback desktop-test fixture with the Sonnet API profile.", flush=True)
    return {
        "deploymentMode": "3p",
        "inferenceProvider": "gateway",
        "inferenceGatewayBaseUrl": gateway.url,
        "inferenceGatewayApiKey": "local-fixture",
        "inferenceModels": json.dumps([model_entry]),
        "managedMcpServers": json.dumps([server]),
        "disableEssentialTelemetry": "true",
        "disableNonessentialTelemetry": "true",
    }


@contextmanager
def user_policy(config, gateway):
    import winreg

    location = r"Software\Policies\Claude"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            existing = winreg.OpenKey(hive, location)
        except FileNotFoundError:
            continue
        existing.Close()
        raise RuntimeError("An existing Claude policy was found on the runner")
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, location) as key:
            for field, value in connector_policy(config, gateway).items():
                winreg.SetValueEx(key, field, 0, winreg.REG_SZ, value)
        yield
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, location)


def installed_windows(binary):
    import psutil
    from pywinauto import Desktop

    for window in Desktop(backend="uia").windows(visible_only=True):
        try:
            if Path(psutil.Process(window.process_id()).exe()) == binary:
                yield window
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue


def enter_prompt(window, editor, send):
    from pywinauto.keyboard import send_keys

    window.set_focus()
    editor.set_focus()
    if not editor.has_keyboard_focus():
        editor.click_input()
    if not editor.has_keyboard_focus():
        raise RuntimeError("The native chat editor did not obtain focus")
    send_keys(PROMPT, with_spaces=True)
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        if PROMPT in editor.window_text() and send.is_enabled():
            send.set_focus()
            if send.has_keyboard_focus():
                send_keys("{SPACE}")
            else:
                send.invoke()
            print(
                "Submitted the verified draft through the native task button.",
                flush=True,
            )
            return
        time.sleep(0.2)
    raise RuntimeError("The native task button did not enable for the verified draft")


def start_turn(binary, model):
    deadline = time.monotonic() + 95
    submitted = False
    labels = []
    while time.monotonic() < deadline:
        if model.last_tools:
            return True
        for window in installed_windows(binary):
            controls = window.descendants()
            labels = [
                c.window_text()
                for c in controls
                if c.element_info.control_type in {"Window", "Text"}
            ]
            buttons = {
                c.window_text(): c
                for c in controls
                if c.element_info.control_type == "Button"
            }
            if any(
                "organization hasn't configured any models"
                in label.casefold().replace("’", "'")
                for label in labels
            ):
                if not submitted:
                    raise RuntimeError(
                        "Model availability was reported before the test prompt"
                    )
                return False
            if "Continue" in buttons and any(
                "custom inference gateway" in label for label in labels
            ):
                buttons["Continue"].invoke()
            elif "Start task" in buttons and not submitted:
                editors = [
                    c
                    for c in controls
                    if c.element_info.control_type == "Edit"
                    and c.is_visible()
                    and c.is_enabled()
                ]
                if len(editors) == 1:
                    enter_prompt(window, editors[0], buttons["Start task"])
                    submitted = True
        time.sleep(0.6)
    raise RuntimeError(
        f"No conversation result. Submitted: {submitted}. Visible labels: {labels[-16:]}"
    )


def connector_discovered(log):
    markers = (
        "[custom3p-mcp] connected",
        "'openjiuwen-computer-use'",
        "toolCount: 2",
        "'stdio'",
    )
    return log.is_file() and any(
        all(marker in line for marker in markers)
        for line in log.read_text(errors="replace").splitlines()
    )


def fixture_model_exclusion(logs):
    for log in logs:
        if not log.is_file():
            continue
        lines = log.read_text(errors="replace").splitlines()
        excluded = any(
            'inferenceModels: "desktop-test" is not an Anthropic model and was removed from the list'
            in line
            for line in lines
        )
        latest = next(
            (
                line
                for line in reversed(lines)
                if "[custom-3p] Model discovery:" in line
            ),
            "",
        )
        if excluded and "picker = 0 (empty)" in latest:
            return "Claude Desktop removed the desktop-test route from inferenceModels and offered zero models."
    raise RuntimeError(
        "The task reported no model without the expected fixture exclusion in the native log. "
        "Check managed-config.txt and model-selection.txt in the local diagnostic report."
    )


def check_connector(family):
    local = Path(os.environ["LOCALAPPDATA"])
    cache = local / "Packages" / family / "LocalCache"
    for root in (
        cache / "Roaming",
        cache / "Local",
        Path(os.environ["APPDATA"]),
        local,
    ):
        log = root / "Claude-3p/logs/main.log"
        if connector_discovered(log):
            print(
                "PASS: the official desktop connected to the released stdio server and discovered its two tools.",
                flush=True,
            )
            return log
    raise RuntimeError(
        "Claude Desktop did not confirm discovery of the two connector tools"
    )


def local_gateway():
    model = Model()
    base = model.server.RequestHandlerClass

    class GatewayHandler(base):
        def do_GET(self):
            if self.path.split("?", 1)[0] == "/v1/models":
                entry = {
                    "type": "model",
                    "id": "desktop-test",
                    "display_name": "Local integration fixture",
                    "created_at": "2026-01-01T00:00:00Z",
                }
                return self.reply(
                    {
                        "data": [entry],
                        "first_id": entry["id"],
                        "last_id": entry["id"],
                        "has_more": False,
                    }
                )
            return super().do_GET()

    model.server.RequestHandlerClass = GatewayHandler
    return model


async def verify(binary, app_id, config, require_chat):
    import psutil

    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Use a fresh hosted Windows desktop for this policy test")
    gateway = local_gateway()
    try:
        with user_policy(json.loads(config.read_bytes()), gateway):
            try:
                await asyncio.create_subprocess_exec(
                    "explorer.exe", "shell:AppsFolder\\" + app_id
                )
                has_model = await asyncio.to_thread(start_turn, binary, gateway)
                connected_log = check_connector(app_id.split("!", 1)[0])
                if not has_model:
                    message = fixture_model_exclusion([connected_log])
                    if require_chat:
                        raise RuntimeError(message)
                    print("CHAT NOT RUN:", message, flush=True)
                    return
                report, _ = await gateway.execute(
                    "probe = 37\nprint('assigned', probe)"
                )
                assert "assigned 37" in report, report
                report, _ = await gateway.execute("print('retained', probe + 5)")
                assert "retained 42" in report, report
                await check_window(lambda: nullcontext(gateway))
                gateway.finish(verified=True)
                print(
                    f"PASS: managed desktop conversation issued {gateway.count} tool calls.",
                    flush=True,
                )
            finally:
                for proc in psutil.process_iter(["name"]):
                    if (proc.info["name"] or "").lower() == "claude.exe":
                        try:
                            if Path(proc.exe()) == binary:
                                proc.terminate()
                        except psutil.NoSuchProcess:
                            continue
    finally:
        gateway.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("app_id")
    parser.add_argument("config", type=Path)
    parser.add_argument("--require-chat", action="store_true")
    args = parser.parse_args()
    asyncio.run(verify(args.binary, args.app_id, args.config, args.require_chat))
