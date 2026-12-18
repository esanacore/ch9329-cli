"""Command line for a CH9329 board."""

import argparse
import importlib.util
import re
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import Path
from queue import SimpleQueue

import serial

from ch9329_cli import protocol
from ch9329_cli.device import (
    MOUSE_BUTTONS,
    Ch9329,
    NoReplyError,
    ReleaseError,
    open_port,
)
from ch9329_cli.keymap import parse_combo, text_to_strokes
from ch9329_cli.linux import local_usb_ids
from ch9329_cli.live import SameComputerError, run_live
from ch9329_cli.protocol import Ch9329Error, ProtocolError
from ch9329_cli.windows import local_hid_ids

NO_REPLY_HELP = """\
Check, in this order:
  1. The board's USB plug is in a powered computer (the board has no other power).
  2. Adapter TX goes to board RX, adapter RX to board TX, and GND to GND.
  3. No jumper caps on CFG0/CFG1. In the other serial modes the chip may type
     these bytes on the target, so check this before trying again.
  4. The baud rate. The factory default is 9600."""

NO_TK_HELP = """\
live mode needs Tk, which this Python does not have. Install it with:
  Fedora:          sudo dnf install python3-tkinter
  Debian, Ubuntu:  sudo apt install python3-tk"""


LOG_CLOSE_S = 2.0  # how long to wait for the last lines of a log


class UserError(Exception):
    """The request cannot be carried out as asked."""


def _hex(data: bytes) -> str:
    return data.hex(" ").upper()


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def _screen_size(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"([1-9]\d*)x([1-9]\d*)", text.lower())
    if not match:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, for example 1920x1080")
    return int(match[1]), int(match[2])


def _print_info(info: protocol.ChipInfo, raw: bytes) -> None:
    print(f"Raw reply:       {_hex(raw)}")
    print(f"Firmware:        {info.version}")
    print(f"USB connected:   {_yes_no(info.usb_connected)}")
    print(f"Num Lock:        {_yes_no(info.num_lock)}")
    print(f"Caps Lock:       {_yes_no(info.caps_lock)}")
    print(f"Scroll Lock:     {_yes_no(info.scroll_lock)}")
    print(
        f"Target asleep:   {_yes_no(info.target_asleep)} (raw 0x{info.sleep_byte:02X})"
    )
    print(f"Reserved bytes:  {_hex(info.reserved)}")


def _print_config(config: protocol.ChipConfig) -> None:
    operating = protocol.describe_mode(config.operating_mode, protocol.OPERATING_MODES)
    serial_mode = protocol.describe_mode(config.serial_mode, protocol.SERIAL_MODES)
    print(f"Operating mode:       {operating}")
    print(f"Serial mode:          {serial_mode}")
    print(f"Address:              0x{config.address:02X}")
    print(f"Baud:                 {config.baud}")
    print(f"Packet interval:      {config.packet_interval_ms} ms")
    print(f"USB VID:PID:          {config.vid:04X}:{config.pid:04X}")
    print(f"USB string flags:     0x{config.usb_string_flags:02X}")
    print(f"ASCII upload gap:     {config.ascii_upload_interval_ms} ms")
    print(f"ASCII release delay:  {config.ascii_release_delay_ms} ms")
    print(f"ASCII auto Enter:     {config.ascii_auto_enter}")
    print(f"ASCII Enter chars:    {_hex(config.ascii_enter_chars)}")
    print(f"ASCII filter chars:   {_hex(config.ascii_filter_chars)}")
    print(f"ASCII fast upload:    {config.ascii_fast_upload}")
    print(
        f"Reserved:             {_hex(config.reserved_a)} | {_hex(config.reserved_b)}"
    )


def _save_backup(path: Path, raw: bytes) -> None:
    """Save the raw reply, never replacing a backup that differs."""
    try:
        with path.open("xb") as file:
            file.write(raw)
    except FileExistsError:
        if path.read_bytes() != raw:
            raise UserError(
                f"{path} already holds a different config. It was left alone; "
                "save to another name."
            ) from None
        print(f"Backup:               {path} already holds these exact bytes")
    else:
        print(f"Backup:               saved {len(raw)} bytes to {path}")


def _cmd_info(chip: Ch9329, args: argparse.Namespace) -> None:
    _print_info(*chip.read_info())


def _cmd_read_config(chip: Ch9329, args: argparse.Namespace) -> None:
    data, raw = chip.read_config_raw()
    # Show and save the bytes before decoding, so a decode problem loses nothing.
    print(f"Raw reply:            {_hex(raw)}")
    if args.save:
        _save_backup(args.save, raw)
    _print_config(protocol.decode_config(data, raw))


def _confirm_injection(args: argparse.Namespace, action: str) -> None:
    """Warn, get a go-ahead, then leave time to focus the right window."""
    print(f"About to {action} on the computer the board is plugged into.")
    print("If that is THIS computer, it goes to whichever window has focus.")
    if not args.yes:
        try:
            answer = input("Open Notepad, then type 'go' here to continue: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() != "go":
            raise UserError("cancelled, nothing was sent")
    for remaining in range(args.delay, 0, -1):
        print(f"Click into Notepad now. Sending in {remaining}...", flush=True)
        time.sleep(1)


def _inject(
    chip: Ch9329, args: argparse.Namespace, action: str, send: Callable[[], None]
) -> None:
    """Check the board is ready, get a go-ahead, then send."""
    info, _ = chip.read_info()
    if not info.usb_connected:
        raise UserError("the board says no computer is connected to its USB plug")
    if args.command == "type" and info.caps_lock:
        raise UserError("Caps Lock is on at the target, so letter case would be wrong")
    _confirm_injection(args, action)
    send()
    print("Done, and everything is released.")


def _cmd_type(chip: Ch9329, args: argparse.Namespace) -> None:
    strokes = text_to_strokes(args.text)
    if not strokes:
        raise UserError("there is no text to type")
    _inject(
        chip,
        args,
        f"type {len(strokes)} characters",
        lambda: chip.type_strokes(strokes),
    )


def _cmd_key(chip: Ch9329, args: argparse.Namespace) -> None:
    modifiers, keys = parse_combo(args.combo)
    _inject(chip, args, f"press {args.combo}", lambda: chip.press_keys(modifiers, keys))


def _cmd_mouse_move(chip: Ch9329, args: argparse.Namespace) -> None:
    if args.screen:
        width, height = args.screen
        protocol.absolute_mouse_report(args.x, args.y, width, height)  # range check
        _inject(
            chip,
            args,
            f"move the mouse to ({args.x}, {args.y})",
            lambda: chip.move_absolute(args.x, args.y, width, height),
        )
    else:
        _inject(
            chip,
            args,
            f"move the mouse by ({args.x}, {args.y})",
            lambda: chip.move_relative(args.x, args.y),
        )


def _cmd_mouse_click(chip: Ch9329, args: argparse.Namespace) -> None:
    _inject(
        chip, args, f"click the {args.button} button", lambda: chip.click(args.button)
    )


@contextmanager
def _log_changes(chip: Ch9329, path: Path | None) -> Iterator[None]:
    """Add a line to the file each time a command starts to go differently.

    For finding out what the board does when the target restarts. It holds no
    keys, text or positions, and no line per key press.
    """
    if path is None:
        yield
        return
    with path.open("a", encoding="utf-8"):
        pass  # fail now, not halfway, if it cannot be written
    last: dict[int, str] = {}
    lines: SimpleQueue[str | None] = SimpleQueue()

    def note(command: int, outcome: str) -> None:
        if last.get(command) != outcome:
            last[command] = outcome
            now = datetime.now().isoformat(sep=" ", timespec="milliseconds")
            lines.put(f"{now}  command {command:02X}  {outcome}\n")

    def write() -> None:
        for line in iter(lines.get, None):
            with suppress(OSError), path.open("a", encoding="utf-8") as file:
                file.write(line)

    # In its own thread, so that a slow disk cannot keep a key held down.
    writer = threading.Thread(target=write, daemon=True)
    writer.start()
    chip.on_outcome = note
    try:
        yield
    finally:
        lines.put(None)
        # Ctrl+C here only ends the wait. It must not hide why live mode ended.
        with suppress(KeyboardInterrupt):
            writer.join(LOG_CLOSE_S)


def _cmd_live(chip: Ch9329, args: argparse.Namespace) -> None:
    if sys.platform not in ("win32", "linux"):
        raise UserError("live mode only works on Windows and Linux for now")
    if _tk_is_missing():
        raise UserError(NO_TK_HELP)
    with _log_changes(chip, args.log):
        _live(chip)


def _tk_is_missing() -> bool:
    # Both parts: a Python built without Tk has the first but not the second.
    parts = ("tkinter", "_tkinter")
    return any(importlib.util.find_spec(part) is None for part in parts)


def _local_ids() -> set[tuple[int, int]]:
    """Return the USB IDs of what is plugged into this computer."""
    return local_usb_ids() if sys.platform == "linux" else local_hid_ids()


def _live(chip: Ch9329) -> None:
    info, _ = chip.read_info()
    if not info.usb_connected:
        raise UserError("the board says no computer is connected to its USB plug")
    # Ask the board for its USB ID, because it can be changed from the default.
    config = protocol.decode_config(*chip.read_config_raw())
    board = (config.vid, config.pid)

    def board_is_here() -> bool:
        return board in _local_ids()

    if board_is_here():
        raise SameComputerError()
    print("Live mode is on. Close its window, or press Alt+F4 in it, to stop.")
    run_live(chip, board_is_here)
    print("Live mode is off, and everything is released.")


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser."""
    parser = argparse.ArgumentParser(
        prog="ch9329", description="Probe and drive a CH9329 keyboard/mouse board."
    )
    parser.add_argument("--port", required=True, help="serial adapter port, e.g. COM5")
    parser.add_argument("--baud", type=int, default=9600, help="default: 9600")
    commands = parser.add_subparsers(dest="command", required=True)

    info = commands.add_parser("info", help="read firmware, USB state, lock LEDs")
    info.set_defaults(run=_cmd_info)

    config = commands.add_parser("read-config", help="read and decode the config")
    config.add_argument("--save", type=Path, metavar="FILE", help="save the raw reply")
    config.set_defaults(run=_cmd_read_config)

    # Shared by every command that acts on the target computer.
    injection = argparse.ArgumentParser(add_help=False)
    injection.add_argument("--yes", action="store_true", help="skip the 'go' prompt")
    injection.add_argument(
        "--delay",
        type=int,
        default=5,
        metavar="SECONDS",
        help="countdown before sending, to change window focus (default: 5)",
    )

    type_ = commands.add_parser(
        "type", parents=[injection], help="type text (US layout)"
    )
    type_.add_argument("text")
    type_.set_defaults(run=_cmd_type)

    key = commands.add_parser("key", parents=[injection], help="press a key combo")
    key.add_argument("combo", help="for example enter, ctrl+a, ctrl+alt+delete")
    key.set_defaults(run=_cmd_key)

    move = commands.add_parser("mouse-move", parents=[injection], help="move the mouse")
    move.add_argument("x", type=int, help="pixels right (or X with --screen)")
    move.add_argument("y", type=int, help="pixels down (or Y with --screen)")
    move.add_argument(
        "--screen",
        type=_screen_size,
        metavar="WxH",
        help="treat x and y as a position on a target screen of this size",
    )
    move.set_defaults(run=_cmd_mouse_move)

    click = commands.add_parser("mouse-click", parents=[injection], help="click")
    click.add_argument("button", nargs="?", choices=list(MOUSE_BUTTONS), default="left")
    click.set_defaults(run=_cmd_mouse_click)

    live = commands.add_parser(
        "live", help="pass your typing and mouse to the other computer"
    )
    live.add_argument(
        "--log",
        type=Path,
        metavar="FILE",
        help="note when the board starts to answer differently; holds no keys or text",
    )
    live.set_defaults(run=_cmd_live)
    return parser


def _print_strange_replies(replies: list[bytes]) -> None:
    for raw in dict.fromkeys(replies):  # each one once, in order
        print(f"Raw bytes: {_hex(raw)}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = build_parser().parse_args(argv)
    chip = None
    try:
        with open_port(args.port, args.baud) as port:
            chip = Ch9329(port)
            args.run(chip, args)
        return 0
    except ProtocolError as error:
        print(f"Unexpected reply: {error}", file=sys.stderr)
        _print_strange_replies([*(chip.strange_replies if chip else []), error.raw])
        print("Stopped. This may not be a CH9329.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        code = 130
    except NoReplyError as error:
        print(f"Error: {error}\n{NO_REPLY_HELP}", file=sys.stderr)
        code = 1
    except ReleaseError as error:
        print(f"Error: {error}", file=sys.stderr)
        # The failed press, if any, then the first failed release.
        for reason in (error.__context__, error.__cause__):
            if reason is not None:
                print(f"Reason: {reason!r}", file=sys.stderr)
        code = 1
    except (
        Ch9329Error,
        UserError,
        serial.SerialException,
        ValueError,
        OSError,
    ) as error:
        print(f"Error: {error}", file=sys.stderr)
        code = 1
    # A strange reply is always shown, even if something else ended the run.
    _print_strange_replies(chip.strange_replies if chip else [])
    return code
