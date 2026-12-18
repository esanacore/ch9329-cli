"""Fill demo.html with what the real commands print and send.

Runs each command against the simulated chip from the tests, so the page cannot
show something the tool does not do. Run it after changing what a command prints
or sends: python scripts/build_demo.py
"""

import contextlib
import io
import json
import re
import shutil  # noqa: F401  argparse loads it late, and it must not see the pretend platform
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from ch9329_cli import cli, device, protocol
from fake_chip import FakeChip

PAGE = ROOT / "demo.html"
DATA = re.compile(
    r'(<script type="application/json" id="examples">\n).*?(\n</script>)', re.S
)

# (arguments, what happens at the other computer, replies that replace the normal ones)
EXAMPLES = [
    (["info"], "Nothing. This only asks the board how it is.", []),
    (["type", "Hi!"], "Hi! appears in the focused window.", []),
    (["key", "ctrl+alt+delete"], "The Windows security screen opens.", []),
    (
        ["mouse-move", "960", "540", "--screen", "1920x1080"],
        "The pointer jumps to the middle of the screen.",
        [],
    ),
    (["mouse-click", "right"], "A menu opens where the pointer is.", []),
    (
        ["key", "enter"],
        "Enter may have been pressed anyway, so look before you try again. "
        "The reply is damaged, so the tool stops and shows it.",
        [None, bytes.fromhex("57AB00820100FF")],
    ),
    (["live"], "Nothing. The board is in this same computer, so it refuses.", []),
]

NAMES = {
    protocol.CMD_GET_INFO: "Ask for status",
    protocol.CMD_KEYBOARD: "Keys",
    protocol.CMD_MOUSE_ABSOLUTE: "Mouse",
    protocol.CMD_MOUSE_RELATIVE: "Mouse",
    protocol.CMD_READ_CONFIG: "Ask for the config",
}


def describe(frame: bytes) -> str:
    """Say in a few words what a frame does."""
    command, data = frame[3], frame[5:-1]
    name = NAMES[command]
    if command in (protocol.CMD_GET_INFO, protocol.CMD_READ_CONFIG):
        return name
    if protocol.holds_something(command, data):
        return f"{name}: press"
    return f"{name}: move" if any(data[2:]) and name == "Mouse" else f"{name}: let go"


def run(arguments: list[str], replies: list) -> tuple[str, list[bytes]]:
    """Return what a command prints and the frames it sends."""
    chip = FakeChip(info=bytes.fromhex("3401010000000000"))  # as the real board replied
    chip.script = list(replies)
    output = io.StringIO()
    with (
        mock.patch.object(cli, "open_port", lambda port, baud: chip),
        mock.patch.object(cli.sys, "platform", "win32"),
        mock.patch.object(cli, "local_hid_ids", lambda: {(0x1A86, 0xE129)}),
        mock.patch.object(cli, "_tk_is_missing", lambda: False),
        mock.patch.object(device.time, "sleep", lambda seconds: None),
        mock.patch(
            "builtins.input", lambda prompt: output.write(f"{prompt}go\n") and "go"
        ),
        contextlib.redirect_stdout(output),
        contextlib.redirect_stderr(output),
    ):
        cli.main(["--port", "COM5", *arguments])
    return output.getvalue(), chip.sent


def build() -> str:
    """Return demo.html with fresh examples."""
    examples = []
    for arguments, target, replies in EXAMPLES:
        output, frames = run(arguments, replies)
        shown = [f"'{word}'" if word == "Hi!" else word for word in arguments]
        if replies:
            shown.append("  (damaged reply)")
        examples.append(
            {
                "command": " ".join(shown),
                "output": output,
                "frames": [[f.hex(" ").upper(), describe(f)] for f in frames],
                "target": target,
            }
        )
    data = json.dumps(examples, indent=1).replace("<", "\\u003c")
    page = PAGE.read_text(encoding="utf-8")
    page, count = DATA.subn(lambda match: match[1] + data + match[2], page)
    assert count == 1, "demo.html has lost its examples block"
    return page


if __name__ == "__main__":
    PAGE.write_text(build(), encoding="utf-8", newline="\n")
