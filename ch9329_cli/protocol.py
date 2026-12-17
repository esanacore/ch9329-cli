"""CH9329 serial frames: build, parse, and decode. No I/O happens here.

Source: WCH "CH9329 Serial Communication Protocol" V1.3, shipped in
CH9329EVT.ZIP. Section numbers in the comments refer to that document.

Frame layout: 57 AB | addr | cmd | len | data... | sum
"""

from dataclasses import dataclass

HEADER = b"\x57\xab"
ADDRESS = 0x00
PREFIX_LENGTH = 5  # header (2), address, command, length
MAX_DATA_LENGTH = 64

CMD_GET_INFO = 0x01
CMD_KEYBOARD = 0x02
CMD_MOUSE_ABSOLUTE = 0x04
CMD_MOUSE_RELATIVE = 0x05
CMD_READ_CONFIG = 0x08

# A good reply echoes the command with 0x80 set, an error reply with 0xC0 set.
REPLY_OK = 0x80
REPLY_ERROR = 0xC0

INFO_LENGTH = 8
CONFIG_LENGTH = 50

# Section 2.3, table 2.
STATUS_SUCCESS = 0x00
STATUS_TEXT = {
    0x00: "success",
    0xE1: "timed out waiting for a serial byte",
    0xE2: "wrong frame header",
    0xE3: "unknown command",
    0xE4: "checksum mismatch",
    0xE5: "bad parameter",
    0xE6: "frame was fine but the command failed",
}

OPERATING_MODES = {
    0: "keyboard + mouse + custom HID",
    1: "keyboard only",
    2: "keyboard + mouse",
    3: "custom HID only",
}
SERIAL_MODES = {0: "protocol", 1: "ASCII", 2: "transparent"}

ABSOLUTE_RANGE = 4096
MAX_RELATIVE_STEP = 127
MAX_WHEEL_STEP = 127


class Ch9329Error(Exception):
    """Base class for everything this package raises on purpose."""


class ProtocolError(Ch9329Error):
    """The bytes received are not the frame we expected.

    The raw bytes are kept so they can be shown instead of guessed at.
    """

    def __init__(self, reason: str, raw: bytes):
        super().__init__(reason)
        self.raw = raw


class ChipError(Ch9329Error):
    """The chip answered with a valid frame that reports a failure."""


@dataclass(frozen=True)
class Frame:
    """One decoded frame."""

    address: int
    command: int
    data: bytes


def checksum(body: bytes) -> int:
    """Return the low byte of the sum of ``body``."""
    return sum(body) & 0xFF


def build_frame(command: int, data: bytes = b"") -> bytes:
    """Return the full frame for ``command``, checksum included."""
    if len(data) > MAX_DATA_LENGTH:
        raise ValueError(f"data is {len(data)} bytes, the limit is {MAX_DATA_LENGTH}")
    body = HEADER + bytes([ADDRESS, command, len(data)]) + data
    return body + bytes([checksum(body)])


def parse_frame(raw: bytes) -> Frame:
    """Decode exactly one frame, rejecting anything malformed."""
    if len(raw) < PREFIX_LENGTH + 1:
        raise ProtocolError("reply is too short to be a frame", raw)
    if raw[:2] != HEADER:
        raise ProtocolError("reply does not start with 57 AB", raw)
    expected_length = PREFIX_LENGTH + raw[4] + 1
    if len(raw) != expected_length:
        raise ProtocolError(
            f"reply is {len(raw)} bytes, its length field implies {expected_length}",
            raw,
        )
    if raw[-1] != checksum(raw[:-1]):
        raise ProtocolError(
            f"checksum is {raw[-1]:02X}, expected {checksum(raw[:-1]):02X}", raw
        )
    return Frame(address=raw[2], command=raw[3], data=raw[PREFIX_LENGTH:-1])


def parse_reply(command: int, raw: bytes) -> bytes:
    """Return the data of a good reply to ``command``.

    Raises:
        ProtocolError: the bytes are not a valid reply to this command.
        ChipError: the chip understood us but reported an error.
    """
    frame = parse_frame(raw)
    if frame.address != ADDRESS:
        raise ProtocolError(f"reply came from address {frame.address:02X}", raw)
    if frame.command == command | REPLY_ERROR and len(frame.data) == 1:
        raise ChipError(
            f"chip rejected command {command:02X}: {_status(frame.data[0])}"
        )
    if frame.command == command:
        raise ProtocolError(
            "our own command came back; check for TX and RX shorted together", raw
        )
    if frame.command != command | REPLY_OK:
        raise ProtocolError(
            f"reply command is {frame.command:02X}, expected {command | REPLY_OK:02X}",
            raw,
        )
    return frame.data


def check_status(command: int, data: bytes, raw: bytes) -> None:
    """Check the one-byte status the chip returns for HID commands."""
    if len(data) != 1:
        raise ProtocolError(f"expected a 1-byte status, got {len(data)} bytes", raw)
    if data[0] != STATUS_SUCCESS:
        raise ChipError(f"command {command:02X} failed: {_status(data[0])}")


def _status(code: int) -> str:
    return f"{STATUS_TEXT.get(code, 'undocumented status')} (0x{code:02X})"


@dataclass(frozen=True)
class ChipInfo:
    """Decoded Get Info reply (section 2.2.1)."""

    version_byte: int
    usb_byte: int
    num_lock: bool
    caps_lock: bool
    scroll_lock: bool
    sleep_byte: int
    reserved: bytes

    @property
    def version(self) -> str:
        """Firmware version; the chip sends ASCII '0' for V1.0, '1' for V1.1."""
        if 0x30 <= self.version_byte <= 0x39:
            return f"V1.{self.version_byte - 0x30}"
        return f"unknown (0x{self.version_byte:02X})"

    @property
    def usb_connected(self) -> bool:
        """True only for the documented "connected and recognised" value."""
        return self.usb_byte == 0x01

    @property
    def target_asleep(self) -> bool:
        """True when the chip reports that the target computer is asleep."""
        return self.sleep_byte == 0x03


def decode_info(data: bytes, raw: bytes) -> ChipInfo:
    """Decode the data of a Get Info reply."""
    if len(data) != INFO_LENGTH:
        raise ProtocolError(f"info is {len(data)} bytes, expected {INFO_LENGTH}", raw)
    if data[1] not in (0x00, 0x01):
        raise ProtocolError(f"undocumented USB state 0x{data[1]:02X}", raw)
    return ChipInfo(
        version_byte=data[0],
        usb_byte=data[1],
        num_lock=bool(data[2] & 0x01),
        caps_lock=bool(data[2] & 0x02),
        scroll_lock=bool(data[2] & 0x04),
        sleep_byte=data[3],
        reserved=data[4:],
    )


@dataclass(frozen=True)
class ChipConfig:
    """Decoded Read Config reply (section 2.2.8), in wire order."""

    operating_mode: int
    serial_mode: int
    address: int
    baud: int
    reserved_a: bytes
    packet_interval_ms: int
    vid: int
    pid: int
    ascii_upload_interval_ms: int
    ascii_release_delay_ms: int
    ascii_auto_enter: int
    ascii_enter_chars: bytes
    ascii_filter_chars: bytes
    usb_string_flags: int
    ascii_fast_upload: int
    reserved_b: bytes


def decode_config(data: bytes, raw: bytes) -> ChipConfig:
    """Decode the data of a Read Config reply."""
    if len(data) != CONFIG_LENGTH:
        raise ProtocolError(
            f"config is {len(data)} bytes, expected {CONFIG_LENGTH}", raw
        )
    return ChipConfig(
        operating_mode=data[0],
        serial_mode=data[1],
        address=data[2],
        baud=int.from_bytes(data[3:7], "big"),
        reserved_a=data[7:9],
        packet_interval_ms=int.from_bytes(data[9:11], "big"),
        # WCH states a byte order only for baud. The others were confirmed on a
        # real board: see "Serial results" in docs/findings.md.
        vid=int.from_bytes(data[11:13], "little"),
        pid=int.from_bytes(data[13:15], "little"),
        ascii_upload_interval_ms=int.from_bytes(data[15:17], "big"),
        ascii_release_delay_ms=int.from_bytes(data[17:19], "big"),
        ascii_auto_enter=data[19],
        ascii_enter_chars=data[20:28],
        ascii_filter_chars=data[28:36],
        usb_string_flags=data[36],
        ascii_fast_upload=data[37],
        reserved_b=data[38:50],
    )


def describe_mode(value: int, names: dict[int, str]) -> str:
    """Explain a mode byte: bit 7 set means the jumper pins chose the mode."""
    source = "set by pins" if value & 0x80 else "set by software"
    mode = value & 0x7F
    return f"{mode}: {names.get(mode, 'undocumented')} ({source}, raw 0x{value:02X})"


def keyboard_report(modifiers: int = 0, keys: tuple[int, ...] = ()) -> bytes:
    """Return the 8-byte keyboard report. No arguments means "release all"."""
    if len(keys) > 6:
        raise ValueError("a keyboard report holds at most 6 ordinary keys")
    return bytes([modifiers, 0x00, *keys]).ljust(8, b"\x00")


def holds_something(command: int, report: bytes) -> bool:
    """Whether a report leaves a key or a mouse button down on the target."""
    if command == CMD_KEYBOARD:
        return any(report)
    return report[1] != 0  # the buttons, in both kinds of mouse report


def relative_mouse_report(buttons: int = 0, dx: int = 0, dy: int = 0) -> bytes:
    """Return the 5-byte relative mouse report. Positive is right and down."""
    if max(abs(dx), abs(dy)) > MAX_RELATIVE_STEP:
        raise ValueError(f"one relative step is limited to +/-{MAX_RELATIVE_STEP}")
    return bytes([0x01, buttons, dx & 0xFF, dy & 0xFF, 0x00])


def absolute_mouse_report(
    x: int, y: int, width: int, height: int, buttons: int = 0, wheel: int = 0
) -> bytes:
    """Return the 7-byte absolute mouse report for a pixel on the target screen.

    ``buttons`` are the ones held down. A positive ``wheel`` scrolls up.
    """
    if abs(wheel) > MAX_WHEEL_STEP:
        raise ValueError(f"one wheel step is limited to +/-{MAX_WHEEL_STEP}")
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError(f"({x}, {y}) is outside the {width}x{height} screen")
    chip_x = x * ABSOLUTE_RANGE // width
    chip_y = y * ABSOLUTE_RANGE // height
    position = chip_x.to_bytes(2, "little") + chip_y.to_bytes(2, "little")
    return bytes([0x02, buttons]) + position + bytes([wheel & 0xFF])


def split_relative_move(dx: int, dy: int) -> list[tuple[int, int]]:
    """Split a long move into steps that fit in one report, along a straight line."""
    count = -(-max(abs(dx), abs(dy)) // MAX_RELATIVE_STEP)  # ceiling division
    if count == 0:
        return []
    points = [(dx * i // count, dy * i // count) for i in range(count + 1)]
    return [(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in zip(points, points[1:])]
