"""Device tests against the simulated chip, mostly about always releasing."""

import pytest
import serial

from ch9329_cli import device
from ch9329_cli.device import Ch9329, NoReplyError, ReleaseError
from ch9329_cli.protocol import ChipError, ProtocolError

from fake_chip import FakeChip, frame

PRESS_A = bytes.fromhex("57AB0002080000040000000000") + b"\x10"
RELEASE_KEYS = bytes.fromhex("57AB0002080000000000000000") + b"\x0c"
PRESS_LEFT = bytes.fromhex("57AB0005050101000000") + b"\x0e"
RELEASE_MOUSE = bytes.fromhex("57AB0005050100000000") + b"\x0d"


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)


@pytest.fixture
def fake():
    return FakeChip()


def test_key_press_is_released(fake):
    Ch9329(fake).press_keys(0, (0x04,))
    assert fake.sent == [PRESS_A, RELEASE_KEYS]


def test_typing_releases_between_characters(fake):
    Ch9329(fake).type_strokes([(0, 0x04), (0, 0x04)])
    assert fake.sent == [PRESS_A, RELEASE_KEYS, PRESS_A, RELEASE_KEYS]


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (b"", NoReplyError),
        (b"\xde\xad\xbe\xef\x00\x00", ProtocolError),
        (frame(0xC2, b"\xe6"), ChipError),
        (frame(0x82, b"\xe5"), ChipError),
        (serial.SerialTimeoutException("write timeout"), serial.SerialException),
        (KeyboardInterrupt(), KeyboardInterrupt),
    ],
)
def test_release_is_sent_when_the_press_fails(fake, failure, expected):
    fake.script = [failure]
    with pytest.raises(expected):
        Ch9329(fake).press_keys(0, (0x04,))
    assert fake.sent == [PRESS_A, RELEASE_KEYS, RELEASE_KEYS]


def test_key_is_let_go_before_waiting_for_the_line_to_go_quiet(fake, monkeypatch):
    sent_at_each_read = []
    read = fake.read

    def recording_read(size):
        sent_at_each_read.append(list(fake.sent))
        return read(size)

    monkeypatch.setattr(fake, "read", recording_read)
    fake.script = [b""]
    with pytest.raises(NoReplyError):
        Ch9329(fake).press_keys(0, (0x04,))
    assert sent_at_each_read[:2] == [[PRESS_A], [PRESS_A, RELEASE_KEYS]]


def test_release_is_sent_when_interrupted_while_holding(fake, monkeypatch):
    def interrupt(seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(device.time, "sleep", interrupt)
    with pytest.raises(KeyboardInterrupt):
        Ch9329(fake).click("left")
    assert fake.sent == [PRESS_LEFT, RELEASE_MOUSE, RELEASE_MOUSE]


def test_interrupt_during_release_still_completes_the_release(fake):
    fake.script = [None, KeyboardInterrupt()]
    with pytest.raises(KeyboardInterrupt):
        Ch9329(fake).press_keys(0, (0x04,))
    assert fake.sent == [PRESS_A, RELEASE_KEYS, RELEASE_KEYS]


@pytest.mark.parametrize(
    "failure",
    [b"", frame(0x82, b"\xe6"), serial.SerialException("gone"), OSError("termios")],
)
def test_release_is_retried_then_reported(fake, failure):
    fake.script = [None, failure, failure, failure]
    with pytest.raises(ReleaseError, match="stuck"):
        Ch9329(fake).press_keys(0, (0x04,))
    assert fake.sent == [PRESS_A] + [RELEASE_KEYS] * 3


def test_late_reply_to_the_press_does_not_confirm_the_release(fake):
    fake.script = [b""] * 5
    fake.late = frame(0x82, b"\x00")
    with pytest.raises(ReleaseError):
        Ch9329(fake).press_keys(0, (0x04,))


def test_leftover_input_is_discarded_before_a_command(fake):
    fake._pending = b"stale"
    info, _ = Ch9329(fake).read_info()
    assert info.usb_connected


def test_typing_stops_at_the_first_error(fake):
    fake.script = [None, None, b""]
    with pytest.raises(NoReplyError):
        Ch9329(fake).type_strokes([(0, 0x04)] * 5)
    assert fake.sent == [PRESS_A, RELEASE_KEYS] * 2 + [RELEASE_KEYS]


def test_long_moves_are_split(fake):
    Ch9329(fake).move_relative(300, 0)
    assert len(fake.sent) == 3
    assert sum(raw[7] for raw in fake.sent) == 300


def test_only_the_agreed_commands_can_be_sent(fake):
    assert device.ALLOWED_COMMANDS == {0x01, 0x02, 0x04, 0x05, 0x08}
    with pytest.raises(ValueError, match="not allowed"):
        Ch9329(fake)._exchange(0x09)
    assert fake.sent == []


def test_port_is_opened_with_timeouts(monkeypatch):
    monkeypatch.setattr(device.serial, "Serial", lambda *args, **kwargs: (args, kwargs))
    expected = (("COM5", 19200), {"timeout": 0.5, "write_timeout": 1})
    assert device.open_port("COM5", 19200) == expected


def test_foreign_bytes_are_all_kept_for_display(fake):
    fake.script = [b"login: \r\nhello"]
    with pytest.raises(ProtocolError) as caught:
        Ch9329(fake).read_info()
    assert caught.value.raw == b"login: \r\nhello"
