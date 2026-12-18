"""US-layout mapping from characters and key names to USB HID usage codes.

The board sends key positions, not characters, so the target computer must be
set to a US keyboard layout for typed symbols to come out right.
"""

import string
from collections.abc import Iterable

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


def _build_virtual_keys() -> dict[int, int]:
    table = {
        0x08: NAMED_KEYS["backspace"],
        0x09: NAMED_KEYS["tab"],
        0x0D: NAMED_KEYS["enter"],
        0x13: NAMED_KEYS["pause"],
        0x14: NAMED_KEYS["capslock"],
        0x1B: NAMED_KEYS["esc"],
        0x20: NAMED_KEYS["space"],
        0x21: NAMED_KEYS["pageup"],
        0x22: NAMED_KEYS["pagedown"],
        0x23: NAMED_KEYS["end"],
        0x24: NAMED_KEYS["home"],
        0x25: NAMED_KEYS["left"],
        0x26: NAMED_KEYS["up"],
        0x27: NAMED_KEYS["right"],
        0x28: NAMED_KEYS["down"],
        0x2C: NAMED_KEYS["printscreen"],
        0x2D: NAMED_KEYS["insert"],
        0x2E: NAMED_KEYS["delete"],
        0x5D: NAMED_KEYS["menu"],
        0x6A: 0x55,  # keypad *
        0x6B: 0x57,  # keypad +
        0x6D: 0x56,  # keypad -
        0x6F: 0x54,  # keypad /
        0x90: NAMED_KEYS["numlock"],
        0x91: NAMED_KEYS["scrolllock"],
    }
    for n in range(1, 13):
        table[0x6F + n] = NAMED_KEYS[f"f{n}"]
    # Windows uses the character codes of A-Z and 0-9 for those keys.
    for character in string.ascii_lowercase + string.digits:
        table[ord(character.upper())] = CHARACTERS[character][1]
    # Keypad digits become the main-row ones, which do not depend on the
    # target's Num Lock.
    for digit in string.digits:
        table[0x60 + int(digit)] = CHARACTERS[digit][1]
    table[0x6E] = CHARACTERS["."][1]
    for code, character in {
        0xBA: ";",
        0xBB: "=",
        0xBC: ",",
        0xBD: "-",
        0xBE: ".",
        0xBF: "/",
        0xC0: "`",
        0xDB: "[",
        0xDC: "\\",
        0xDD: "]",
        0xDE: "'",
    }.items():
        table[code] = CHARACTERS[character][1]
    return table


# Windows virtual-key code (US layout) to usage code, for live mode.
VIRTUAL_KEYS = _build_virtual_keys()


def _build_x11_keys() -> dict[int, int]:
    table = {
        0xFF08: 0x08,  # BackSpace
        0xFF09: 0x09,  # Tab
        0xFE20: 0x09,  # ISO_Left_Tab, which is what X11 calls Shift+Tab
        0xFF0D: 0x0D,  # Return
        0xFF8D: 0x0D,  # KP_Enter
        0xFF13: 0x13,  # Pause
        0xFF6B: 0x13,  # Break, which is Ctrl+Pause
        0xFFE5: 0x14,  # Caps_Lock
        0xFF1B: 0x1B,  # Escape
        0xFF55: 0x21,  # Prior (Page Up)
        0xFF56: 0x22,  # Next (Page Down)
        0xFF57: 0x23,  # End
        0xFF50: 0x24,  # Home
        0xFF51: 0x25,  # Left
        0xFF52: 0x26,  # Up
        0xFF53: 0x27,  # Right
        0xFF54: 0x28,  # Down
        0xFF61: 0x2C,  # Print
        0xFF15: 0x2C,  # Sys_Req, which is Alt+Print
        0xFF63: 0x2D,  # Insert
        0xFFFF: 0x2E,  # Delete
        0xFF67: 0x5D,  # Menu
        0xFFAA: 0x6A,  # KP_Multiply
        0xFFAB: 0x6B,  # KP_Add
        0xFFAD: 0x6D,  # KP_Subtract
        0xFFAE: 0x6E,  # KP_Decimal
        0xFFAF: 0x6F,  # KP_Divide
        0xFF7F: 0x90,  # Num_Lock
        0xFF14: 0x91,  # Scroll_Lock
        # The keypad with Num Lock off.
        0xFF9A: 0x21,  # KP_Prior
        0xFF9B: 0x22,  # KP_Next
        0xFF9C: 0x23,  # KP_End
        0xFF95: 0x24,  # KP_Home
        0xFF96: 0x25,  # KP_Left
        0xFF97: 0x26,  # KP_Up
        0xFF98: 0x27,  # KP_Right
        0xFF99: 0x28,  # KP_Down
        0xFF9E: 0x2D,  # KP_Insert
        0xFF9F: 0x2E,  # KP_Delete
        # Keys that send nothing when pressed alone.
        0xFFE1: 0xA0,  # Shift_L
        0xFFE2: 0xA1,  # Shift_R
        0xFFE3: 0xA2,  # Control_L
        0xFFE4: 0xA3,  # Control_R
        0xFFE9: 0xA4,  # Alt_L
        0xFFEA: 0xA5,  # Alt_R
        0xFFE7: 0xA4,  # Meta_L, which is Shift+Alt
        0xFFE8: 0xA5,  # Meta_R
        0xFE03: 0xA5,  # ISO_Level3_Shift (AltGr)
        0xFFEB: 0x5B,  # Super_L
        0xFFEC: 0x5C,  # Super_R
    }
    for n in range(12):
        table[0xFFBE + n] = 0x70 + n  # F1 to F12
    for n in range(10):
        table[0xFFB0 + n] = 0x60 + n  # KP_0 to KP_9
    # X11 names a character key by the character it types, shifted or not. Windows
    # names the key itself, so "!" and "1" are the same key there.
    main_keys = {
        usage: key for key, usage in VIRTUAL_KEYS.items() if not 0x60 <= key <= 0x6F
    }
    for character, (_, usage) in CHARACTERS.items():
        if character.isprintable():
            table[ord(character)] = main_keys[usage]
    return table


# X11 key symbol to Windows virtual-key code, so that live mode on Linux can use
# the same key handling as on Windows.
X11_KEYS = _build_x11_keys()


def text_to_strokes(text: str) -> list[Stroke]:
    """Convert text to strokes, refusing the whole text if any character is unknown."""
    text = text.replace("\r\n", "\n")
    unknown = sorted(set(text) - CHARACTERS.keys())
    if unknown:
        raise ValueError(f"no US-layout key for: {', '.join(map(repr, unknown))}")
    return [CHARACTERS[character] for character in text]


def undo_caps_lock(strokes: Iterable[Stroke]) -> list[Stroke]:
    """Flip Shift on the letters, so text comes out right with Caps Lock on."""
    letters = range(0x04, 0x1E)
    return [(mods ^ SHIFT if key in letters else mods, key) for mods, key in strokes]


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
