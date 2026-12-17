"""A simulated CH9329 that behaves like an open serial port."""

INFO_CONNECTED = bytes([0x38, 0x01, 0x00, 0x00, 0, 0, 0, 0])

# Laid out as in section 2.2.8. Neighbouring and similar fields get different
# values, not always WCH's defaults, so that a misaligned decoder cannot pass.
CONFIG = (
    bytes([0x82, 0x80, 0x00])
    + bytes.fromhex("00002580")  # 9600 baud
    + bytes.fromhex("0800")  # reserved
    + bytes.fromhex("0003")  # packet interval
    + bytes.fromhex("861A29E1")  # VID 1A86, PID E129
    + bytes.fromhex("0005")  # ASCII upload interval
    + bytes.fromhex("0002")  # ASCII release delay
    + bytes([0x01])  # auto Enter
    + bytes.fromhex("0D0000000A000000")  # Enter characters
    + b"<<<<>>>>"  # filter characters
    + bytes([0x87])  # string flags
    + bytes([0x00])  # fast upload
    + bytes(range(12))  # reserved
)


def frame(command: int, data: bytes) -> bytes:
    """Build a frame without using the code under test."""
    body = bytes([0x57, 0xAB, 0x00, command, len(data)]) + data
    return body + bytes([sum(body) % 256])


class FakeChip:
    """Answers each written frame like the chip would, and records it.

    Put bytes or an exception in ``script`` to override the next replies;
    ``None`` means "answer normally". Bytes in ``late`` arrive after a read has
    timed out, like a slow reply.
    """

    def __init__(self, info: bytes = INFO_CONNECTED, config: bytes = CONFIG):
        self.info = info
        self.config = config
        self.script: list = []
        self.sent: list[bytes] = []
        self.late = b""
        self._timed_out = False
        self._pending = b""

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return None

    def reset_input_buffer(self) -> None:
        self._pending = b""

    def write(self, raw: bytes) -> None:
        self.sent.append(raw)
        override = self.script.pop(0) if self.script else None
        if isinstance(override, BaseException):
            raise override
        self._deliver_late()
        self._pending += self._reply(raw) if override is None else override

    def _deliver_late(self) -> None:
        if self._timed_out:
            self._pending, self.late = self._pending + self.late, b""

    def read(self, size: int) -> bytes:
        self._deliver_late()
        self._timed_out = self._timed_out or len(self._pending) < size
        chunk, self._pending = self._pending[:size], self._pending[size:]
        return chunk

    def _reply(self, raw: bytes) -> bytes:
        command = raw[3]
        data = {0x01: self.info, 0x08: self.config}.get(command, b"\x00")
        return frame(command | 0x80, data)

    @property
    def injected(self) -> list[bytes]:
        """Every frame sent that acts on the target computer."""
        return [raw for raw in self.sent if raw[3] not in (0x01, 0x08)]
