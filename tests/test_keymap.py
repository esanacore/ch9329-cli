"""Key mapping tests. Codes are from appendix 1 of WCH's protocol document."""

import string

import pytest

from ch9329_cli.keymap import (
    MODIFIERS,
    NAMED_KEYS,
    VIRTUAL_KEYS,
    X11_KEYS,
    parse_combo,
    text_to_strokes,
    undo_caps_lock,
)

SHIFT = 0x02


def test_all_printable_ascii_can_be_typed():
    printable = string.ascii_letters + string.digits + string.punctuation + " "
    strokes = text_to_strokes(printable)
    assert len(set(strokes)) == len(printable) == 95


@pytest.mark.parametrize(
    ("character", "stroke"),
    [
        ("a", (0, 0x04)),
        ("Z", (SHIFT, 0x1D)),
        ("\n", (0, 0x28)),
        ("\t", (0, 0x2B)),
    ],
)
def test_us_layout(character, stroke):
    assert text_to_strokes(character) == [stroke]


def test_symbol_keys_in_code_order():
    codes = [*range(0x1E, 0x28), *range(0x2D, 0x32), *range(0x33, 0x39)]
    plain, shifted = r"1234567890-=[]\;'`,./", '!@#$%^&*()_+{}|:"~<>?'
    assert text_to_strokes(plain) == [(0, code) for code in codes]
    assert text_to_strokes(shifted) == [(SHIFT, code) for code in codes]


def test_named_keys_in_code_order():
    editing = "enter esc backspace tab space".split()
    navigation = (
        "printscreen scrolllock pause insert home pageup delete end pagedown "
        "right left down up numlock"
    ).split()
    assert [NAMED_KEYS[name] for name in editing] == [*range(0x28, 0x2D)]
    assert [NAMED_KEYS[name] for name in navigation] == [*range(0x46, 0x54)]
    assert (NAMED_KEYS["capslock"], NAMED_KEYS["menu"]) == (0x39, 0x65)


def test_modifier_bits():
    order = "ctrl shift alt win rctrl rshift ralt rwin".split()
    assert [MODIFIERS[name] for name in order] == [1 << bit for bit in range(8)]


def test_windows_line_ending_is_one_enter():
    assert text_to_strokes("\r\n") == [(0, 0x28)]


def test_unknown_characters_refuse_the_whole_text():
    with pytest.raises(ValueError, match="é"):
        text_to_strokes("café")


@pytest.mark.parametrize(
    ("combo", "expected"),
    [
        ("enter", (0, (0x28,))),
        ("ctrl+alt+delete", (0x05, (0x4C,))),
        ("Ctrl+A", (0x01, (0x04,))),
        ("win", (0x08, ())),
        ("ralt+rwin", (0xC0, ())),
        ("ctrl + shift + esc", (0x03, (0x29,))),
        ("ctrl+plus", (0x03, (0x2E,))),
        ("f1", (0, (0x3A,))),
        ("f12", (0, (0x45,))),
        ("a+b+a", (0, (0x04, 0x05))),
    ],
)
def test_parse_combo(combo, expected):
    assert parse_combo(combo) == expected


@pytest.mark.parametrize("combo", ["", "ctrl+", "ctrl++", "nope", "a+b+c+d+e+f+g"])
def test_bad_combos_are_rejected(combo):
    with pytest.raises(ValueError):
        parse_combo(combo)


@pytest.mark.parametrize(
    ("virtual_key", "code"),
    [
        (0x41, 0x04),  # A
        (0x5A, 0x1D),  # Z
        (0x30, 0x27),  # 0
        (0x31, 0x1E),  # 1
        (0x0D, 0x28),  # Enter
        (0x25, 0x50),  # Left
        (0x26, 0x52),  # Up
        (0x27, 0x4F),  # Right
        (0x28, 0x51),  # Down
        (0x2E, 0x4C),  # Delete
        (0x70, 0x3A),  # F1
        (0x7B, 0x45),  # F12
        (0x60, 0x27),  # keypad 0
        (0x69, 0x26),  # keypad 9
        (0xBA, 0x33),  # ;
        (0xC0, 0x35),  # `
        (0xDC, 0x31),  # backslash
        (0xDE, 0x34),  # '
    ],
)
def test_windows_virtual_keys(virtual_key, code):
    assert VIRTUAL_KEYS[virtual_key] == code


def test_live_mode_can_type_every_us_key():
    reachable = set(VIRTUAL_KEYS.values())
    assert {code for _, code in text_to_strokes(string.printable[:95])} <= reachable
    assert set(NAMED_KEYS.values()) <= reachable


def test_caps_lock_only_changes_letters():
    strokes = text_to_strokes("aZ1!- \n")
    flipped = undo_caps_lock(strokes)
    assert flipped[:2] == text_to_strokes("Az")
    assert flipped[2:] == strokes[2:]


@pytest.mark.parametrize(
    ("symbol", "code"),
    [
        (ord("a"), 0x04),
        (ord("A"), 0x04),  # the same key: Shift comes from the event, not the name
        (ord("1"), 0x1E),
        (ord("!"), 0x1E),
        (ord("~"), 0x35),
        (ord(" "), 0x2C),
        (0xFF0D, 0x28),  # Return
        (0xFE20, 0x2B),  # Shift+Tab has its own name
        (0xFFFF, 0x4C),  # Delete
        (0xFFC9, 0x45),  # F12
        (0xFFB7, 0x24),  # keypad 7 with Num Lock on types 7
        (0xFF95, 0x4A),  # keypad 7 with Num Lock off is Home
        (0xFF8D, 0x28),  # keypad Enter
    ],
)
def test_x11_keys_reach_the_same_codes_as_windows_keys(symbol, code):
    assert VIRTUAL_KEYS[X11_KEYS[symbol]] == code


def test_every_key_windows_can_send_has_an_x11_name():
    assert set(X11_KEYS.values()) >= set(VIRTUAL_KEYS)


def test_x11_keys_cover_all_printable_ascii():
    printable = string.ascii_letters + string.digits + string.punctuation + " "
    assert all(ord(character) in X11_KEYS for character in printable)
    assert 0x0A not in X11_KEYS  # Enter and Tab have names, not character codes


def test_x11_keys_that_are_not_sent_are_the_modifiers():
    silent = {key for key in X11_KEYS.values() if key not in VIRTUAL_KEYS}
    assert silent == {0x5B, 0x5C, *range(0xA0, 0xA6)}
