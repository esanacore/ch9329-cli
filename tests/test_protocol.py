"""Frame tests. Expected frames are literals from WCH's protocol document V1.3."""

import pytest

from ch9329_cli import protocol
from ch9329_cli.protocol import ChipError, ProtocolError

from fake_chip import CONFIG, frame


@pytest.mark.parametrize(
    ("command", "data", "expected"),
    [
        (0x01, b"", "57 AB 00 01 00 03"),
        (0x08, b"", "57 AB 00 08 00 0A"),
        (
            0x02,
            protocol.keyboard_report(0, (0x04,)),
            "57 AB 00 02 08 00 00 04 00 00 00 00 00 10",
        ),
        (0x02, protocol.keyboard_report(), "57 AB 00 02 08 00 00 00 00 00 00 00 00 0C"),
        (
            0x02,
            protocol.keyboard_report(2, (0x04,)),
            "57 AB 00 02 08 02 00 04 00 00 00 00 00 12",
        ),
        (
            0x05,
            protocol.relative_mouse_report(buttons=1),
            "57 AB 00 05 05 01 01 00 00 00 0E",
        ),
        (0x05, protocol.relative_mouse_report(), "57 AB 00 05 05 01 00 00 00 00 0D"),
        (
            0x05,
            protocol.relative_mouse_report(dx=-3),
            "57 AB 00 05 05 01 00 FD 00 00 0A",
        ),
        (
            0x05,
            protocol.relative_mouse_report(dy=5),
            "57 AB 00 05 05 01 00 00 05 00 12",
        ),
        (
            0x04,
            protocol.absolute_mouse_report(100, 100, 1280, 768),
            "57 AB 00 04 07 02 00 40 01 15 02 00 67",
        ),
    ],
)
def test_frames_match_the_vendor_document(command, data, expected):
    assert protocol.build_frame(command, data) == bytes.fromhex(expected)


def test_build_frame_rejects_oversized_data():
    with pytest.raises(ValueError):
        protocol.build_frame(0x02, bytes(65))


def test_parse_reply_returns_data():
    assert (
        protocol.parse_reply(0x02, bytes.fromhex("57AB00820100") + b"\x85") == b"\x00"
    )


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (b"", "too short"),
        (bytes.fromhex("57AB0081"), "too short"),
        (bytes.fromhex("AB57008101008401"), "does not start"),
        (frame(0x82, b"\x00")[:-1], "length field"),
        (frame(0x82, b"\x00") + b"\x00", "length field"),
        (frame(0x82, b"\x00")[:-1] + b"\xff", "checksum"),
        (frame(0x81, b"\x00"), "expected 82"),
        (frame(0x02, b"\x00"), "shorted"),
        (bytes.fromhex("57AB0182010086"), "address 01"),
    ],
)
def test_malformed_replies_are_rejected_with_their_raw_bytes(raw, reason):
    with pytest.raises(ProtocolError, match=reason) as caught:
        protocol.parse_reply(0x02, raw)
    assert caught.value.raw == raw


def test_every_single_bit_flip_in_a_reply_is_rejected():
    good = frame(0x81, bytes([0x38, 1, 0, 0, 0, 0, 0, 0]))
    for position in range(len(good) * 8):
        bad = bytearray(good)
        bad[position // 8] ^= 1 << (position % 8)
        with pytest.raises(ProtocolError):
            protocol.parse_reply(0x01, bytes(bad))


def test_error_reply_names_the_documented_status():
    with pytest.raises(ChipError, match="checksum mismatch"):
        protocol.parse_reply(0x02, frame(0xC2, b"\xe4"))


def test_failed_status_is_an_error():
    with pytest.raises(ChipError, match="command failed"):
        protocol.check_status(0x02, b"\xe6", b"")
    protocol.check_status(0x02, b"\x00", b"")


def test_decode_info():
    info = protocol.decode_info(bytes([0x31, 0x01, 0x01, 0x03, 1, 2, 3, 4]), b"")
    assert info.version == "V1.1"
    assert info.usb_connected
    assert (info.num_lock, info.caps_lock, info.scroll_lock) == (True, False, False)
    assert info.target_asleep
    assert info.reserved == bytes([1, 2, 3, 4])


def test_decode_info_reports_disconnected_usb():
    assert not protocol.decode_info(
        bytes([0x30, 0, 2, 0, 0, 0, 0, 0]), b""
    ).usb_connected


def test_decode_info_does_not_guess():
    assert (
        "0x7F" in protocol.decode_info(bytes([0x7F, 1, 0, 0, 0, 0, 0, 0]), b"").version
    )
    with pytest.raises(ProtocolError, match="USB state"):
        protocol.decode_info(bytes([0x38, 2, 0, 0, 0, 0, 0, 0]), b"")
    with pytest.raises(ProtocolError, match="7 bytes"):
        protocol.decode_info(bytes(7), b"")


def test_decode_config_reads_every_field():
    assert protocol.decode_config(CONFIG, b"") == protocol.ChipConfig(
        operating_mode=0x82,
        serial_mode=0x80,
        address=0,
        baud=9600,
        reserved_a=bytes.fromhex("0800"),
        packet_interval_ms=3,
        vid=0x1A86,
        pid=0xE129,
        ascii_upload_interval_ms=5,
        ascii_release_delay_ms=2,
        ascii_auto_enter=1,
        ascii_enter_chars=bytes.fromhex("0D0000000A000000"),
        ascii_filter_chars=b"<<<<>>>>",
        usb_string_flags=0x87,
        ascii_fast_upload=0,
        reserved_b=bytes(range(12)),
    )


def test_replies_captured_from_the_real_board():
    info_raw = bytes.fromhex("57 AB 00 81 08 34 01 01 00 00 00 00 00 C1")
    info = protocol.decode_info(protocol.parse_reply(0x01, info_raw), info_raw)
    assert (info.version, info.usb_connected, info.num_lock) == ("V1.4", True, True)

    config_raw = bytes.fromhex(
        "57 AB 00 88 32 80 80 00 00 00 25 80 08 00 00 03 86 1A 29 E1 00 00 00 01 00 0D"
    )
    config_raw += bytes(29) + b"\x24"
    config = protocol.decode_config(protocol.parse_reply(0x08, config_raw), config_raw)
    assert (config.vid, config.pid, config.baud) == (0x1A86, 0xE129, 9600)
    assert (config.packet_interval_ms, config.ascii_release_delay_ms) == (3, 1)
    assert config.ascii_enter_chars[0] == 0x0D


def test_decode_config_rejects_wrong_length():
    with pytest.raises(ProtocolError, match="49 bytes"):
        protocol.decode_config(CONFIG[:-1], b"")


def test_describe_mode():
    text = protocol.describe_mode(0x81, protocol.SERIAL_MODES)
    assert "ASCII" in text and "set by pins" in text
    assert "set by software" in protocol.describe_mode(0x02, protocol.OPERATING_MODES)
    assert "undocumented" in protocol.describe_mode(0x7F, protocol.SERIAL_MODES)


def test_reports_reject_out_of_range_values():
    with pytest.raises(ValueError):
        protocol.keyboard_report(0, tuple(range(4, 11)))
    with pytest.raises(ValueError):
        protocol.relative_mouse_report(dx=128)
    for x, y in [(-1, 0), (0, -1), (1920, 0), (0, 1080)]:
        with pytest.raises(ValueError):
            protocol.absolute_mouse_report(x, y, 1920, 1080)


def test_absolute_corner_stays_inside_the_chip_range():
    report = protocol.absolute_mouse_report(7679, 4319, 7680, 4320)
    assert int.from_bytes(report[2:4], "little") <= 4095
    assert int.from_bytes(report[4:6], "little") <= 4095


@pytest.mark.parametrize(
    "move", [(0, 0), (1, 0), (127, -127), (128, 0), (-128, 5), (1000, -333), (-7, 2000)]
)
def test_split_relative_move_adds_up_and_fits(move):
    steps = protocol.split_relative_move(*move)
    assert (sum(x for x, _ in steps), sum(y for _, y in steps)) == move
    assert all(abs(x) <= 127 and abs(y) <= 127 for x, y in steps)
    assert len(steps) == -(-max(map(abs, move)) // 127)


def test_absolute_report_with_a_button_held():
    report = protocol.absolute_mouse_report(0, 0, 4096, 4096, buttons=1)
    expected = bytes.fromhex("57 AB 00 04 07 02 01 00 00 00 00 00 10")
    assert protocol.build_frame(0x04, report) == expected


@pytest.mark.parametrize(
    ("wheel", "byte"), [(1, 0x01), (127, 0x7F), (-1, 0xFF), (-127, 0x81)]
)
def test_wheel_byte(wheel, byte):
    assert protocol.absolute_mouse_report(0, 0, 9, 9, wheel=wheel)[6] == byte


def test_wheel_out_of_range_is_refused():
    with pytest.raises(ValueError, match="wheel"):
        protocol.absolute_mouse_report(0, 0, 9, 9, wheel=-128)
