"""Try the live window with no board. It prints what would be sent.

No serial port is opened, so nothing can reach another computer. Use it to
check the window on a new system before a board is involved:
python scripts/try_window.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from ch9329_cli import cli, live, protocol
from ch9329_cli.device import Ch9329
from ch9329_cli.keymap import CHARACTERS, MODIFIERS, NAMED_KEYS
from ch9329_cli.protocol import Ch9329Error
from fake_chip import FakeChip

KEY_NAMES = {code: name for name, code in NAMED_KEYS.items()} | {
    code: character
    for character, (modifiers, code) in CHARACTERS.items()
    if modifiers == 0 and character.isprintable() and character != " "
}
KEY_NAMES |= {
    0x54: "keypad /",
    0x55: "keypad *",
    0x56: "keypad -",
    0x57: "keypad +",
    0x58: "keypad enter",
    0x63: "keypad .",
} | {0x59 + n: f"keypad {(n + 1) % 10}" for n in range(10)}
BUTTON_NAMES = {0x01: "left", 0x02: "right", 0x04: "middle"}


def explain(frame: bytes) -> str | None:
    """Say what a frame would do at the other computer. None for a status request."""
    command, data = frame[3], frame[5:-1]
    if command == protocol.CMD_KEYBOARD:
        held = [name for name, bit in MODIFIERS.items() if data[0] & bit]
        held += [KEY_NAMES.get(code, hex(code)) for code in data[2:] if code]
        return "Keys   " + (" + ".join(held) or "(let go)")
    if command == protocol.CMD_MOUSE_ABSOLUTE:
        last = protocol.ABSOLUTE_RANGE - 1
        across = int.from_bytes(data[2:4], "little") * 100 // last
        down = int.from_bytes(data[4:6], "little") * 100 // last
        text = f"Mouse  {across}% across, {down}% down"
        buttons = [name for bit, name in BUTTON_NAMES.items() if data[1] & bit]
        if buttons:
            text += ", holding " + " + ".join(buttons)
        wheel = data[6] - 256 if data[6] > 127 else data[6]
        if wheel:
            text += f", wheel {wheel:+}"
        return text
    return None


class TalkingChip(FakeChip):
    """A simulated chip that prints what each frame means."""

    def write(self, raw: bytes) -> None:
        line = explain(raw)
        if line:
            print(line, flush=True)
        super().write(raw)


def main() -> int:
    """Run the window until it is closed, and return the exit code."""
    if cli._tk_is_missing():
        print(f"Error: {cli.NO_TK_HELP}", file=sys.stderr)
        return 1
    print("Nothing is sent anywhere: this is a simulated board.")
    print("Type and use the mouse in the window. Close it to stop.")
    try:
        live.run_live(Ch9329(TalkingChip()), lambda: False)
    except Ch9329Error as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
