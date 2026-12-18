"""End-to-end CLI tests against the simulated chip."""

import threading
from functools import partial
from pathlib import Path

import pytest
import serial

from ch9329_cli import cli, device
from ch9329_cli.linux import local_usb_ids

from fake_chip import CONFIG, FakeChip, frame


@pytest.fixture
def fake(monkeypatch):
    chip = FakeChip()
    monkeypatch.setattr(cli, "open_port", lambda port, baud: chip)
    monkeypatch.setattr(device.time, "sleep", lambda seconds: None)
    return chip


def answer(monkeypatch, reply):
    monkeypatch.setattr("builtins.input", lambda prompt: reply)


def run(*args):
    return cli.main(["--port", "COM5", *args])


def test_info(fake, capsys):
    assert run("info") == 0
    output = capsys.readouterr().out
    assert "Firmware:        V1.8" in output
    assert "USB connected:   yes" in output
    assert "57 AB 00 81 08" in output


def test_read_config_saves_the_raw_reply(fake, tmp_path, capsys):
    backup = tmp_path / "config-backup.bin"
    assert run("read-config", "--save", str(backup)) == 0
    assert backup.read_bytes() == frame(0x88, CONFIG)
    assert "1A86:E129" in capsys.readouterr().out
    assert run("read-config", "--save", str(backup)) == 0


def test_an_existing_backup_is_never_replaced(fake, tmp_path, capsys):
    backup = tmp_path / "config-backup.bin"
    backup.write_bytes(b"the original")
    assert run("read-config", "--save", str(backup)) == 1
    assert backup.read_bytes() == b"the original"
    assert "57 AB 00 88 32" in capsys.readouterr().out


def test_config_of_unexpected_length_is_still_shown_and_saved(fake, tmp_path, capsys):
    fake.config = CONFIG[:-1]
    backup = tmp_path / "config-backup.bin"
    assert run("read-config", "--save", str(backup)) == 1
    assert backup.read_bytes() == frame(0x88, CONFIG[:-1])
    assert "Raw bytes: 57 AB 00 88 31" in capsys.readouterr().err


@pytest.mark.parametrize(
    "command",
    [["type", "hi"], ["key", "enter"], ["mouse-move", "5", "5"], ["mouse-click"]],
)
@pytest.mark.parametrize("reply", ["", "no", "y"])
def test_nothing_is_injected_without_go(fake, monkeypatch, command, reply):
    answer(monkeypatch, reply)
    assert run(*command) == 1
    assert fake.injected == []


def test_no_terminal_means_no_injection(fake, monkeypatch):
    def closed(prompt):
        raise EOFError

    monkeypatch.setattr("builtins.input", closed)
    assert run("type", "hi") == 1
    assert fake.injected == []


def test_type_after_go(fake, monkeypatch):
    answer(monkeypatch, "go")
    assert run("type", "Hi") == 0
    assert [raw[5:8].hex() for raw in fake.injected] == [
        "02000b",
        "000000",
        "00000c",
        "000000",
    ]


def test_yes_skips_the_prompt_but_not_the_countdown(fake, monkeypatch):
    waits = []
    monkeypatch.setattr(device.time, "sleep", waits.append)
    assert run("mouse-move", "1", "0", "--yes") == 0
    assert waits == [1] * 5
    assert run("mouse-move", "1", "0", "--yes", "--delay", "2") == 0
    assert waits == [1] * 7


@pytest.mark.parametrize(("button", "bits"), [("left", 1), ("right", 2), ("middle", 4)])
def test_mouse_click_presses_and_releases_the_right_button(fake, button, bits):
    assert run("mouse-click", button, "--yes") == 0
    assert [raw[6] for raw in fake.injected] == [bits, 0]


@pytest.mark.parametrize(
    ("info", "command"),
    [
        (bytes([0x38, 0, 0, 0, 0, 0, 0, 0]), ["mouse-click"]),
        (bytes([0x38, 1, 2, 0, 0, 0, 0, 0]), ["type", "hi"]),
    ],
)
def test_injection_is_refused_when_the_target_is_not_ready(fake, info, command):
    fake.info = info
    assert run(*command, "--yes") == 1
    assert fake.injected == []


def test_injection_is_refused_when_the_device_is_not_a_ch9329(fake, capsys):
    fake.script = [b"hello, I am a modem\r\n"]
    assert run("type", "hi", "--yes") == 1
    assert fake.injected == []
    assert "Raw bytes: 68 65 6C 6C 6F" in capsys.readouterr().err


@pytest.mark.parametrize(
    "command",
    [
        ["type", "café"],
        ["type", ""],
        ["key", "nope"],
        ["mouse-move", "1920", "0", "--screen", "1920x1080"],
    ],
)
def test_bad_requests_fail_before_anything_is_sent(fake, command):
    assert run(*command, "--yes") == 1
    assert fake.sent == []


def test_mouse_move_accepts_negative_offsets(fake):
    assert run("mouse-move", "-3", "5", "--yes") == 0
    assert fake.injected == [frame(0x05, bytes.fromhex("0100FD0500"))]


def test_mouse_move_to_a_screen_position(fake):
    assert run("mouse-move", "100", "300", "--screen", "1280x768", "--yes") == 0
    assert fake.injected == [frame(0x04, bytes.fromhex("02004001400600"))]


@pytest.mark.parametrize(("extra", "reply"), [([], 0x85), (["--screen", "9x9"], 0x84)])
def test_a_rejected_move_is_an_error(fake, extra, reply):
    fake.script = [None, frame(reply, b"\xe6")]
    assert run("mouse-move", "1", "1", "--yes", *extra) == 1


def test_silent_board_gives_wiring_help(fake, capsys):
    fake.script = [b""]
    assert run("info") == 1
    assert "Adapter TX goes to board RX" in capsys.readouterr().err


def test_unconfirmed_release_shows_the_raw_bytes(fake, capsys):
    # info answers, the press gets garbage, then every release fails.
    fake.script = [None, b"\xde\xad\xbe\xef\x00", b"", b"login", b"", b""]
    assert run("key", "a", "--yes") == 1
    errors = capsys.readouterr().err
    assert "stuck" in errors
    assert "DE AD BE EF 00" in errors and "6C 6F 67 69 6E" in errors


def test_partial_reply_shows_the_raw_bytes(fake, capsys):
    fake.script = [b"\x57\xab\x00"]
    assert run("info") == 1
    assert "Raw bytes: 57 AB 00" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("error", "code"), [(serial.SerialException("busy"), 1), (KeyboardInterrupt(), 130)]
)
def test_failures_to_open_the_port_exit_cleanly(monkeypatch, error, code):
    def fail(port, baud):
        raise error

    monkeypatch.setattr(cli, "open_port", fail)
    assert run("info") == code


@pytest.fixture
def live_mode(monkeypatch):
    """Windows, with no board plugged into this computer, and no real window."""
    calls = []
    monkeypatch.setattr(cli.sys, "platform", "win32")
    monkeypatch.setattr(cli, "_tk_is_missing", lambda: False)
    monkeypatch.setattr(cli, "local_hid_ids", lambda: {(0x1A86, 0x7523)})
    monkeypatch.setattr(cli, "run_live", lambda chip, here: calls.append(here()))
    return calls


def test_live_starts_when_the_board_is_elsewhere(fake, live_mode):
    assert run("live") == 0
    assert live_mode == [False]


def test_live_refuses_when_the_board_is_in_this_computer(
    fake, live_mode, monkeypatch, capsys
):
    monkeypatch.setattr(cli, "local_hid_ids", lambda: {(0x1A86, 0xE129)})
    assert run("live") == 1
    assert live_mode == [] and fake.injected == []
    assert "without end" in capsys.readouterr().err


def test_live_notices_the_board_moving_to_this_computer(fake, live_mode, monkeypatch):
    plugged_in = set()
    monkeypatch.setattr(cli, "local_hid_ids", lambda: plugged_in)
    seen = []

    def window(chip, board_is_here):
        seen.append(board_is_here())
        plugged_in.add((0x1A86, 0xE129))
        seen.append(board_is_here())

    monkeypatch.setattr(cli, "run_live", window)
    assert run("live") == 0
    assert seen == [False, True]


def test_live_recognises_a_board_with_a_changed_usb_id(fake, live_mode, monkeypatch):
    changed = bytes.fromhex("34127856")  # VID 1234, PID 5678
    fake.config = CONFIG.replace(bytes.fromhex("861A29E1"), changed)
    monkeypatch.setattr(cli, "local_hid_ids", lambda: {(0x1234, 0x5678)})
    assert run("live") == 1
    assert live_mode == []


def test_live_refuses_when_windows_cannot_list_devices(fake, live_mode, monkeypatch):
    def fail():
        raise OSError("access denied")

    monkeypatch.setattr(cli, "local_hid_ids", fail)
    assert run("live") == 1
    assert live_mode == []


def test_live_refuses_without_a_target(fake, live_mode):
    fake.info = bytes(8)
    assert run("live") == 1
    assert live_mode == []


def test_live_is_refused_where_it_cannot_work(fake, live_mode, monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "platform", "darwin")
    assert run("live") == 1
    assert fake.sent == []
    assert "Windows and Linux" in capsys.readouterr().err


def test_live_on_linux_asks_linux_what_is_plugged_in(fake, live_mode, monkeypatch):
    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(cli, "local_usb_ids", lambda: {(0x1D6B, 0x0002)})
    assert run("live") == 0
    assert live_mode == [False]

    monkeypatch.setattr(cli, "local_usb_ids", lambda: {(0x1A86, 0xE129)})
    assert run("live") == 1
    assert live_mode == [False]


def test_live_on_linux_refuses_when_the_device_list_is_missing(
    fake, live_mode, monkeypatch, tmp_path, capsys
):
    """The board could be in this computer without a trace."""
    release = tmp_path / "osrelease"
    release.write_text("6.17.9\n")
    lookup = partial(local_usb_ids, tmp_path / "none", release)
    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(cli, "local_usb_ids", lookup)
    assert run("live") == 1
    assert live_mode == [] and fake.injected == []
    assert "none" in capsys.readouterr().err


def test_live_inside_wsl_is_refused(fake, live_mode, monkeypatch, tmp_path, capsys):
    """Its device list has entries, but not those of the computer itself."""
    devices, release = tmp_path / "devices", tmp_path / "osrelease"
    (devices / "usb1").mkdir(parents=True)
    (devices / "usb1" / "idVendor").write_text("1d6b\n")
    (devices / "usb1" / "idProduct").write_text("0002\n")
    release.write_text("6.6.87.2-microsoft-standard-WSL2\n")
    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(cli, "local_usb_ids", partial(local_usb_ids, devices, release))
    assert run("live") == 1
    assert live_mode == [] and fake.injected == []
    assert "WSL" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("found", "missing"),
    [
        (set(), True),
        ({"tkinter"}, True),  # a Python that was built without Tk
        ({"_tkinter"}, True),
        ({"tkinter", "_tkinter"}, False),
    ],
)
def test_tk_is_looked_for_without_loading_it(monkeypatch, found, missing):
    monkeypatch.setattr(
        cli.importlib.util, "find_spec", lambda name: name if name in found else None
    )
    assert cli._tk_is_missing() is missing


def test_the_help_does_not_tie_live_to_one_system(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "(Windows)" not in capsys.readouterr().out


def test_live_without_tk_says_how_to_get_it(fake, live_mode, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_tk_is_missing", lambda: True)
    assert run("live") == 1
    assert fake.sent == [] and live_mode == []
    assert "python3-tkinter" in capsys.readouterr().err


def test_every_strange_reply_is_shown_once(fake, live_mode, monkeypatch, capsys):
    """Even if something else is what ended live mode."""

    def window(chip, board_is_here):
        chip.strange_replies += [b"\xde\xad", b"\xbe\xef", b"\xde\xad"]
        raise OSError("something else")

    monkeypatch.setattr(cli, "run_live", window)
    assert run("live") == 1
    shown = capsys.readouterr().err
    assert "something else" in shown
    assert shown.count("DE AD") == 1 and shown.count("BE EF") == 1


def test_garbage_then_a_dead_adapter_shows_both(fake, monkeypatch, capsys):
    gone = serial.SerialException("gone")
    fake.script = [None, None, b"garbage!!", gone, gone]
    assert run("key", "a", "--yes", "--delay", "0") == 1
    shown = capsys.readouterr().err
    assert "stuck" in shown and b"garbage!!".hex(" ").upper() in shown


def logged(log):
    """The (command, outcome) pairs in a log, without the times."""
    return [tuple(line.split("  ")[1:]) for line in log.read_text().splitlines()]


def test_the_log_shows_each_change_once(fake, live_mode, monkeypatch, tmp_path):
    log = tmp_path / "board.log"
    log.write_text("time  command 02  an earlier run\n")

    def window(chip, board_is_here):
        for _ in range(3):
            chip.press_keys(0x02, (0x0B,))
        fake.script = [None, frame(0xC2, b"\xe6")]  # the second one is the release
        chip.press_keys(0x02, (0x0B,))
        fake.script = [None, b""]
        chip.press_keys(0x02, (0x0B,))

    monkeypatch.setattr(cli, "run_live", window)
    assert run("live", "--log", str(log)) == 0
    outcomes = [outcome for command, outcome in logged(log) if command == "command 02"]
    assert outcomes == [
        "an earlier run",
        "answered 00",
        "ChipError: chip rejected command 02: "
        "frame was fine but the command failed (0xE6)",
        "answered 00",
        "NoReplyError: no reply from the board",
        "answered 00",
    ]
    assert ("command 01", "answered 38 01 00 00 00 00 00 00") in logged(log)


KEY = bytes([0x02, 0, 0x0B, 0, 0, 0, 0, 0])  # Shift+H
PLACE = bytes([0x02, 0, 0xD2, 0x04, 0x09, 0x03, 0])  # (1234, 777)


@pytest.mark.parametrize(
    ("command", "report", "reply", "outcome"),
    [
        (0x02, KEY, None, "answered 00"),
        (0x02, KEY, frame(0x02, KEY), "ProtocolError: strange reply"),
        (0x02, KEY, frame(0x82, KEY), "answered 8 bytes"),
        (0x02, KEY, frame(0x02, KEY)[:-1] + b"\x18", "ProtocolError: strange reply"),
        (0x04, PLACE, None, "answered 00"),
        (0x04, PLACE, frame(0x04, PLACE), "ProtocolError: strange reply"),
        (0x04, PLACE, frame(0x84, PLACE), "answered 7 bytes"),
    ],
)
def test_the_log_never_holds_what_was_sent(
    fake, live_mode, monkeypatch, tmp_path, command, report, reply, outcome
):
    log = tmp_path / "board.log"

    def window(chip, board_is_here):
        fake.script = [reply]
        chip._send_report(command, report)

    monkeypatch.setattr(cli, "run_live", window)
    run("live", "--log", str(log))
    assert logged(log)[-1] == (f"command {command:02X}", outcome)


def test_a_slow_or_broken_log_does_not_hold_a_key_down(
    fake, live_mode, monkeypatch, tmp_path
):
    log = tmp_path / "board.log"
    finish = threading.Event()
    real_open = Path.open
    opened = []

    def slow_open(path, *args, **options):
        opened.append(path)
        if len(opened) > 1:  # the first one is the check at the start
            finish.wait(5)
            raise OSError("the disk is gone")
        return real_open(path, *args, **options)

    def window(chip, board_is_here):
        chip.press_keys(0, (0x04,))
        assert len(fake.injected) == 2  # pressed and let go, with the disk stuck
        assert not finish.is_set()
        finish.set()

    monkeypatch.setattr(Path, "open", slow_open)
    monkeypatch.setattr(cli, "run_live", window)
    assert run("live", "--log", str(log)) == 0


@pytest.mark.parametrize("problem", ["no such folder", "is a folder", "read-only"])
def test_a_log_that_cannot_be_written_is_refused_at_the_start(
    fake, live_mode, tmp_path, problem
):
    log = tmp_path / "board.log"
    if problem == "no such folder":
        log = tmp_path / "missing" / "board.log"
    elif problem == "is a folder":
        log.mkdir()
    else:
        log.touch()
        log.chmod(0o444)
    assert run("live", "--log", str(log)) == 1
    assert live_mode == [] and fake.sent == []
    if problem == "read-only":
        log.chmod(0o666)  # or Windows cannot delete it


def test_the_log_carries_on_after_a_write_that_failed(
    fake, live_mode, monkeypatch, tmp_path
):
    log = tmp_path / "board.log"
    real_open = Path.open
    opened = []

    def flaky_open(path, *args, **options):
        opened.append(path)
        if len(opened) == 2:  # the first line, after the check at the start
            raise OSError("busy")
        return real_open(path, *args, **options)

    monkeypatch.setattr(Path, "open", flaky_open)
    monkeypatch.setattr(cli, "run_live", lambda chip, here: chip.press_keys(0, (4,)))
    assert run("live", "--log", str(log)) == 0
    assert logged(log)[-1] == ("command 02", "answered 00")


def test_ctrl_c_while_the_log_closes_does_not_hide_a_stuck_key(
    fake, live_mode, monkeypatch, tmp_path, capsys
):
    def window(chip, board_is_here):
        raise device.ReleaseError()

    def interrupted(thread, timeout=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run_live", window)
    monkeypatch.setattr(threading.Thread, "join", interrupted)
    assert run("live", "--log", str(tmp_path / "board.log")) == 1
    assert "stuck down" in capsys.readouterr().err
