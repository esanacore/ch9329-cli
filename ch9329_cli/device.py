"""Talk to a CH9329 over an open serial port.

Safety rules enforced here, so no caller can skip them:
  * Only the commands in ALLOWED_COMMANDS can be sent. Writing config,
    changing USB strings, resetting, and factory reset are not among them.
  * Every key or button press is followed by a release, even on an error or
    Ctrl+C.
"""

import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager

import serial

from ch9329_cli import protocol
from ch9329_cli.keymap import Stroke
from ch9329_cli.protocol import Ch9329Error, ProtocolError

ALLOWED_COMMANDS = frozenset(
    {
        protocol.CMD_GET_INFO,
        protocol.CMD_KEYBOARD,
        protocol.CMD_MOUSE_ABSOLUTE,
        protocol.CMD_MOUSE_RELATIVE,
        protocol.CMD_READ_CONFIG,
    }
)

# WCH's document: no answer within 500 ms means the exchange failed.
REPLY_TIMEOUT_S = 0.5
HOLD_S = 0.02
CLICK_HOLD_S = 0.05
RELEASE_ATTEMPTS = 3

MOUSE_BUTTONS = {"left": 0x01, "right": 0x02, "middle": 0x04}


class NoReplyError(Ch9329Error):
    """Nothing at all came back."""


class ReleaseError(Ch9329Error):
    """A press was sent but the release was never confirmed."""


def open_port(port: str, baud: int) -> serial.Serial:
    """Open ``port`` as 8N1 with the timeouts this module relies on."""
    return serial.Serial(port, baud, timeout=REPLY_TIMEOUT_S, write_timeout=1)


class Ch9329:
    """One CH9329 on an open serial port."""

    def __init__(self, port: serial.Serial):
        self._port = port

    def read_info(self) -> tuple[protocol.ChipInfo, bytes]:
        """Return the decoded chip info and the raw reply."""
        data, raw = self._exchange(protocol.CMD_GET_INFO)
        return protocol.decode_info(data, raw), raw

    def read_config_raw(self) -> tuple[bytes, bytes]:
        """Return the config data and the raw reply, not yet decoded."""
        return self._exchange(protocol.CMD_READ_CONFIG)

    def press_keys(self, modifiers: int, keys: tuple[int, ...]) -> None:
        """Press a combination once, then release everything."""
        report = protocol.keyboard_report(modifiers, keys)
        with self._released_after(protocol.CMD_KEYBOARD, protocol.keyboard_report):
            self._send_report(protocol.CMD_KEYBOARD, report)
            time.sleep(HOLD_S)

    def type_strokes(self, strokes: Iterable[Stroke]) -> None:
        """Type strokes one at a time, releasing after each."""
        for modifiers, key in strokes:
            self.press_keys(modifiers, (key,))

    def move_relative(self, dx: int, dy: int) -> None:
        """Move the pointer by an offset, in as many steps as needed."""
        for step_x, step_y in protocol.split_relative_move(dx, dy):
            report = protocol.relative_mouse_report(dx=step_x, dy=step_y)
            self._send_report(protocol.CMD_MOUSE_RELATIVE, report)

    def move_absolute(self, x: int, y: int, width: int, height: int) -> None:
        """Move the pointer to a pixel on a target screen of the given size."""
        report = protocol.absolute_mouse_report(x, y, width, height)
        self._send_report(protocol.CMD_MOUSE_ABSOLUTE, report)

    def click(self, button: str) -> None:
        """Press and release one mouse button where the pointer is."""
        report = protocol.relative_mouse_report(buttons=MOUSE_BUTTONS[button])
        with self._released_after(
            protocol.CMD_MOUSE_RELATIVE, protocol.relative_mouse_report
        ):
            self._send_report(protocol.CMD_MOUSE_RELATIVE, report)
            time.sleep(CLICK_HOLD_S)

    @contextmanager
    def mouse_session(self) -> Iterator[Callable[[int, int, int, int], None]]:
        """Yield ``set_mouse(x, y, buttons, wheel)``, which can hold buttons down.

        Buttons may stay down from one call to the next, for dragging. Leaving
        the block lets go of them, where the pointer last was. Positions are on
        the chip's own 4096 x 4096 grid, which covers the target's screen.
        """
        grid = protocol.ABSOLUTE_RANGE
        position = (0, 0)
        held = False

        def set_mouse(x: int, y: int, buttons: int, wheel: int) -> None:
            nonlocal position, held
            report = protocol.absolute_mouse_report(x, y, grid, grid, buttons, wheel)
            position = (x, y)
            held = held or buttons != 0
            self._send_report(protocol.CMD_MOUSE_ABSOLUTE, report)
            held = buttons != 0

        def released() -> bytes | None:
            return (
                protocol.absolute_mouse_report(*position, grid, grid) if held else None
            )

        with self._released_after(protocol.CMD_MOUSE_ABSOLUTE, released):
            yield set_mouse

    @contextmanager
    def _released_after(
        self, command: int, release_report: Callable[[], bytes | None]
    ) -> Iterator[None]:
        """Send the release report on the way out, unless it is None by then."""
        try:
            yield
        except BaseException:
            # Let go at once, so the key is not held long enough to repeat.
            # Then wait for the line to go quiet: a late reply to the failed
            # press must not be taken as confirmation of the release below.
            released = release_report()
            if released is not None:
                self._write_and_drain(command, released)
            raise
        finally:
            released = release_report()
            if released is not None:
                self._release(command, released)

    def _release(self, command: int, released: bytes) -> None:
        interrupt = None
        failure = None
        for _ in range(RELEASE_ATTEMPTS):
            try:
                self._send_report(command, released)
                break
            except KeyboardInterrupt as error:
                interrupt = error  # finish releasing, then honour Ctrl+C
            except Exception as error:  # whatever went wrong, keep trying to release
                failure = failure or error
        else:
            raise ReleaseError(
                "the release was not confirmed, so a key or button may be stuck down. "
                "Unplug the board's USB plug to clear it."
            ) from failure
        if interrupt is not None:
            raise interrupt

    def _write_and_drain(self, command: int, report: bytes) -> None:
        try:
            self._port.write(protocol.build_frame(command, report))
            self._port.read(protocol.MAX_DATA_LENGTH)
        except serial.SerialException:
            pass  # the confirmed release that follows will report a dead port

    def _send_report(self, command: int, report: bytes) -> None:
        data, raw = self._exchange(command, report)
        protocol.check_status(command, data, raw)

    def _exchange(self, command: int, data: bytes = b"") -> tuple[bytes, bytes]:
        """Send one command and return (reply data, raw reply)."""
        if command not in ALLOWED_COMMANDS:
            raise ValueError(f"command 0x{command:02X} is not allowed by this tool")
        self._port.reset_input_buffer()
        self._port.write(protocol.build_frame(command, data))
        raw = self._read_reply()
        return protocol.parse_reply(command, raw), raw

    def _read_reply(self) -> bytes:
        raw = self._port.read(protocol.PREFIX_LENGTH)
        if not raw:
            raise NoReplyError("no reply from the board")
        if len(raw) < protocol.PREFIX_LENGTH:
            raise ProtocolError("reply stopped in the middle of a frame", raw)
        if raw[:2] != protocol.HEADER or raw[4] > protocol.MAX_DATA_LENGTH:
            # Not a CH9329 frame. Collect what else arrived so it can be shown.
            raw += self._port.read(protocol.MAX_DATA_LENGTH)
            raise ProtocolError("reply is not a CH9329 frame", raw)
        return raw + self._port.read(raw[4] + 1)
