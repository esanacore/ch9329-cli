"""US-layout mapping from characters and key names to USB HID usage codes.

The board sends key positions, not characters, so the target computer must be
set to a US keyboard layout for typed symbols to come out right.
"""

import string

Stroke = tuple[int, int]  # (modifier bits, HID usage code)

CTRL, SHIFT, ALT, WIN = 0x01, 0x02, 0x04, 0x08

MODIFIERS = {
    "ctrl": CTRL,
    "shift": SHIFT,
    "alt": ALT,
    "win": WIN,
    "rctrl": CTRL << 4,
    "rshift": SHIFT << 4,
    "ralt": ALT << 4,
    "rwin": WIN << 4,
}

NAMED_KEYS = {
    "enter": 0x28,
    "esc": 0x29,
    "backspace": 0x2A,
    "tab": 0x2B,
    "space": 0x2C,
    "capslock": 0x39,
    **{f"f{n}": 0x39 + n for n in range(1, 13)},
    "printscreen": 0x46,
    "scrolllock": 0x47,
    "pause": 0x48,
    "insert": 0x49,
    "home": 0x4A,
    "pageup": 0x4B,
    "delete": 0x4C,
    "end": 0x4D,
    "pagedown": 0x4E,
    "right": 0x4F,
    "left": 0x50,
    "down": 0x51,
    "up": 0x52,
    "numlock": 0x53,
    "menu": 0x65,
}

# (plain character, shifted character, usage code)
_SYMBOL_KEYS = [
    ("1", "!", 0x1E),
    ("2", "@", 0x1F),
    ("3", "#", 0x20),
    ("4", "$", 0x21),
    ("5", "%", 0x22),
    ("6", "^", 0x23),
    ("7", "&", 0x24),
    ("8", "*", 0x25),
    ("9", "(", 0x26),
    ("0", ")", 0x27),
    ("-", "_", 0x2D),
    ("=", "+", 0x2E),
    ("[", "{", 0x2F),
    ("]", "}", 0x30),
    ("\\", "|", 0x31),
    (";", ":", 0x33),
    ("'", '"', 0x34),
    ("`", "~", 0x35),
    (",", "<", 0x36),
    (".", ">", 0x37),
    ("/", "?", 0x38),
]


def _build_characters() -> dict[str, Stroke]:
    table = {" ": (0, 0x2C), "\n": (0, 0x28), "\t": (0, 0x2B)}
    for offset, letter in enumerate(string.ascii_lowercase):
        table[letter] = (0, 0x04 + offset)
        table[letter.upper()] = (SHIFT, 0x04 + offset)
    for plain, shifted, code in _SYMBOL_KEYS:
        table[plain] = (0, code)
        table[shifted] = (SHIFT, code)
    return table


CHARACTERS = _build_characters()


def text_to_strokes(text: str) -> list[Stroke]:
    """Convert text to strokes, refusing the whole text if any character is unknown."""
    text = text.replace("\r\n", "\n")
    unknown = sorted(set(text) - CHARACTERS.keys())
    if unknown:
        raise ValueError(f"no US-layout key for: {', '.join(map(repr, unknown))}")
    return [CHARACTERS[character] for character in text]


def parse_combo(combo: str) -> tuple[int, tuple[int, ...]]:
    """Parse a combo such as ``ctrl+alt+delete`` into (modifier bits, usage codes).

    Letters are case-insensitive, so ``Ctrl+A`` does not add Shift. Use the
    word ``plus`` for the + key, because + is the separator.
    """
    modifiers = 0
    keys: list[int] = []
    for part in combo.lower().split("+"):
        name = part.strip()
        if name in MODIFIERS:
            modifiers |= MODIFIERS[name]
            continue
        if name in NAMED_KEYS:
            extra, code = 0, NAMED_KEYS[name]
        elif name == "plus":
            extra, code = CHARACTERS["+"]
        elif name in CHARACTERS:
            extra, code = CHARACTERS[name]
        else:
            raise ValueError(f"unknown key {name!r} in combo {combo!r}")
        modifiers |= extra
        if code not in keys:
            keys.append(code)
    if len(keys) > 6:
        raise ValueError("a combo can hold at most 6 ordinary keys")
    return modifiers, tuple(keys)
