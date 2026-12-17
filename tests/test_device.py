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


def drag_report(buttons, x):
    data = bytes([0x02, buttons]) + x.to_bytes(2, "little") + bytes(3)
    return frame(0x04, data)


def test_mouse_session_holds_a_button_between_calls(fake):
    with Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0)
        set_mouse(2, 0, 1, 0, 0)
        set_mouse(3, 0, 0, 0, 0)
    assert fake.sent == [drag_report(1, 1), drag_report(1, 2), drag_report(0, 3)]


def test_leaving_a_mouse_session_lets_go_where_the_pointer_is(fake):
    with Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0)
        set_mouse(2, 0, 1, 0, 0)
    assert fake.sent[-1] == drag_report(0, 2)


@pytest.mark.parametrize("failing_call", [0, 1, 2])
def test_mouse_session_lets_go_after_an_error(fake, failing_call):
    fake.script = [None] * failing_call + [b""]
    with pytest.raises(NoReplyError), Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0)
        set_mouse(2, 0, 1, 0, 0)
        set_mouse(3, 0, 0, 0, 0)
    at = failing_call + 1
    assert fake.sent[failing_call + 1 :] == [drag_report(0, at)] * 2


def test_an_unconfirmed_button_release_is_reported(fake):
    fake.script = [None, b"", b"", b""]
    with pytest.raises(ReleaseError), Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0)


def held_keys(modifiers):
    return frame(0x02, bytes([modifiers]) + bytes(7))


def test_a_modifier_is_held_around_a_click(fake):
    with Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0x01)
        set_mouse(2, 0, 1, 0, 0x01)
        set_mouse(2, 0, 0, 0, 0x01)
        set_mouse(3, 0, 0, 0, 0)
    assert fake.sent == [
        held_keys(0x01),
        drag_report(1, 1),
        drag_report(1, 2),
        drag_report(0, 2),
        held_keys(0),
        drag_report(0, 3),
    ]


def test_a_modifier_can_change_during_a_drag(fake):
    with Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0)
        set_mouse(2, 0, 1, 0, 0x01)
        set_mouse(3, 0, 0, 0, 0)
    assert [raw for raw in fake.sent if raw[3] == 0x02] == [held_keys(1), held_keys(0)]
    assert fake.sent.index(held_keys(0)) < fake.sent.index(drag_report(0, 3))


def test_a_modifier_is_let_go_after_one_scroll(fake):
    with Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 0, 1, 0x01)
        assert fake.sent[0] == held_keys(0x01)
        assert fake.sent[-1] == held_keys(0)
        assert len(fake.sent) == 3


def test_leaving_a_mouse_session_lets_go_of_button_then_modifier(fake):
    with Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0x03)
    assert fake.sent[-2:] == [drag_report(0, 1), held_keys(0)]


def test_a_key_tapped_during_a_drag_does_not_lose_the_modifier(fake):
    chip = Ch9329(fake)
    with chip.mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0x01)
        chip.press_keys(0x01, (0x04,))  # its release lets go of Ctrl as well
        del fake.sent[:]
        set_mouse(2, 0, 1, 0, 0x01)
        assert fake.sent == [held_keys(0x01), drag_report(1, 2)]


@pytest.mark.parametrize("failing_call", range(5))
def test_modifier_and_button_are_let_go_after_an_error(fake, failing_call):
    fake.script = [None] * failing_call + [b""]
    with pytest.raises(NoReplyError), Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0x01)
        set_mouse(2, 0, 1, 0, 0x03)
        set_mouse(3, 0, 0, 0, 0x03)
    keys = [raw for raw in fake.sent if raw[3] == 0x02]
    buttons = [raw[6] for raw in fake.sent if raw[3] == 0x04]
    assert keys[-1] == held_keys(0)
    assert not buttons or buttons[-1] == 0


def test_a_modifier_is_let_go_even_if_the_button_release_fails(fake):
    fake.script = [None, None, b"", b"", b""]
    with pytest.raises(ReleaseError), Ch9329(fake).mouse_session() as set_mouse:
        set_mouse(1, 0, 1, 0, 0x01)
    assert fake.sent[-1] == held_keys(0)


def test_the_line_goes_quiet_even_if_the_immediate_release_cannot_be_written(fake):
    # The press is answered late, the immediate release cannot be written, and
    # the confirmed releases are lost. The late answer must not count for them.
    fake.script = [b"", serial.SerialException("busy"), b"", b"", b""]
    reads = []
    read = fake.read

    def recording_read(size):
        reads.append(len(fake.sent))
        return read(size)

    fake.read = recording_read
    with pytest.raises(ReleaseError):
        Ch9329(fake).press_keys(0, (0x04,))
    assert reads[:2] == [1, 2]  # one read for the press, one to drain the line


def test_a_second_mouse_session_holds_the_modifier_again(fake):
    chip = Ch9329(fake)
    for _ in range(2):
        del fake.sent[:]
        with chip.mouse_session() as set_mouse:
            set_mouse(1, 0, 1, 0, 0x01)
        assert fake.sent[0] == held_keys(0x01)
        assert fake.sent[-1] == held_keys(0)


def test_a_strange_release_reply_is_reported_even_if_the_retry_works(fake):
    fake.script = [None, b"garbage!!"]
    with pytest.raises(ProtocolError) as caught:
        Ch9329(fake).press_keys(0, (0x04,))
    assert caught.value.raw.startswith(b"garbage")
    assert fake.sent[-1] == held_keys(0)


def test_buttons_are_let_go_even_if_the_keys_cannot_be(fake):
    chip = Ch9329(fake)
    chip.may_be_down |= {0x02, 0x04}
    fake.script = [b"", b"", b""]
    with pytest.raises(ReleaseError):
        chip.release_everything(7, 9)
    assert fake.sent[-1][3] == 0x04
    assert chip.may_be_down == {0x02}
