"""Write once through a real host and check the target, sibling and foreground process independently."""

import argparse
import asyncio
import json
import os
import plistlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from stdio import connect


async def mac_fixture(root):
    bundle = root / "FieldForm.app"
    binary = bundle / "Contents/MacOS/FieldForm"
    binary.parent.mkdir(parents=True)
    (bundle / "Contents/Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleExecutable": binary.name,
                "CFBundleIdentifier": "org.openjiuwen.tests.fieldform",
                "CFBundleName": "FieldForm",
                "CFBundlePackageType": "APPL",
            }
        )
    )
    compiler = await asyncio.create_subprocess_exec(
        "swiftc", str(Path(__file__).with_name("field-form.swift")), "-o", str(binary)
    )
    if await compiler.wait():
        raise RuntimeError("Cannot compile the AppKit field fixture")
    return bundle


async def snapshot(root, role, child, predicate):
    path = root / f"{role}.json"
    latest = {}
    for _ in range(160):
        if child.returncode is not None:
            raise RuntimeError(f"{role} exited with {child.returncode}")
        if path.exists():
            latest = json.loads(path.read_bytes())
            if predicate(latest):
                return latest
        await asyncio.sleep(0.05)
    raise AssertionError(f"{role} did not reach the expected state: {latest}")


async def check(client):
    mac = sys.platform == "darwin"
    if not mac and os.name != "nt":
        raise RuntimeError("The native field fixture requires macOS or Windows")
    title = "Field verification " + uuid4().hex[:10]
    marker = "cu" + uuid4().hex[:14]
    initial = {"target": "", "adjacent": "adjacent", "sibling": "sibling"}
    with TemporaryDirectory(prefix="plugin-field-") as directory:
        root = Path(directory)
        bundle = await mac_fixture(root) if mac else None
        children = {}
        try:
            for role in ("form", "guard"):
                if mac:
                    command = [
                        "open",
                        "-ngW" if role == "form" else "-nW",
                        str(bundle),
                        "--args",
                    ]
                else:
                    command = [
                        "powershell.exe",
                        "-NoProfile",
                        "-STA",
                        "-File",
                        str(Path(__file__).with_name("field-form.ps1")),
                    ]
                child = await asyncio.create_subprocess_exec(
                    *command, directory, title, role
                )
                children[role] = child
                started = await snapshot(
                    root, role, child, lambda state: bool(state["fields"])
                )
                if role == "form":
                    (root / "previous-front").write_text(str(started["front"]))
            guard = await snapshot(
                root, "guard", children["guard"], lambda s: s["front"] == s["pid"]
            )
            if mac:
                selection = (
                    "form_windows = computer.list_windows(app_name='FieldForm').windows\n"
                    f"write_window, = [w for w in form_windows if w.title == {title!r}]\n"
                    "write_app = computer.app(write_window.app_id)\n"
                    "write_scope = {'window': write_window.window_ref}"
                )
            else:
                selection = f"write_app = computer.app(window_title={title!r})\nwrite_scope = {{}}"
            observe = "write_app.read(view='tree', full=True, **write_scope)"
            text, _ = await client.execute(selection + "\n" + observe)
            assert "Target field" in text and "Adjacent field" in text, text
            front = guard["pid"]
            before = await snapshot(
                root, "form", children["form"], lambda s: s["front"] == front
            )
            assert before["fields"] == initial and guard["fields"] == {
                "guard": "guard"
            }, (before, guard)
            (root / "armed").touch()
            try:
                receipt, _ = await client.execute(
                    f"write_app.element('Target field', **write_scope).type_text({marker!r})"
                )
            except Exception as error:
                # Give the fixture's observer a tick to publish a possible late effect.
                await asyncio.sleep(0.2)
                states = {
                    role: json.loads((root / f"{role}.json").read_bytes())
                    for role in children
                }
                error.add_note(
                    f"Native fields after the write error, without replay: {states}"
                )
                raise
            # Never retry a write. The native application, not the dispatch receipt, determines its outcome.
            try:
                form = await snapshot(
                    root,
                    "form",
                    children["form"],
                    lambda s: s["fields"]["target"] == marker,
                )
            except AssertionError as error:
                guard = json.loads((root / "guard.json").read_bytes())
                raise AssertionError((str(error), guard, receipt)) from error
            readback, _ = await client.execute(observe)
            assert marker in readback, readback
            form = json.loads((root / "form.json").read_bytes())
            guard = json.loads((root / "guard.json").read_bytes())
            assert form["fields"] == {**initial, "target": marker}, form
            assert guard["fields"] == {"guard": "guard"}, guard
            assert (
                form["changedFields"] == ["target"] and guard["changedFields"] == []
            ), (form, guard)
            assert form["atChange"], form
            retained = form["front"] == guard["front"] == front and set(
                form["observedFront"]
            ) == {front}
            if mac:
                assert retained and set(form["atChange"]) == {front}, (form, guard)
            owners = {front: "guard", form["pid"]: "target process"}
            during = sorted({owners.get(pid, "other") for pid in form["atChange"]})
            print(
                f"PASS field write: target contains the unique marker once; adjacent, sibling and foreground "
                f"fields preserved; model read it back; one write, zero retries; foreground retained={retained}, "
                f"at input={during}, after readback={owners.get(form['front'], 'other')}.",
                flush=True,
            )
        finally:
            (root / "stop").touch()
            for child in children.values():
                try:
                    await asyncio.wait_for(child.wait(), timeout=8)
                except TimeoutError:
                    child.terminate()
                    await child.wait()


async def direct(command):
    async with connect(command) as client:
        await check(client)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("provide the installed MCP server command and its arguments")
    asyncio.run(asyncio.wait_for(direct(command), 170))
