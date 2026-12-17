"""Key mapping tests. Codes are from appendix 1 of WCH's protocol document."""

import string

import pytest

from ch9329_cli.keymap import MODIFIERS, NAMED_KEYS, parse_combo, text_to_strokes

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
