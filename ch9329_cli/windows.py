"""The few questions live mode has to ask Windows itself."""

import ctypes
import re
from ctypes import wintypes

_RIDI_DEVICENAME = 0x20000007
_FAILED = 0xFFFFFFFF
_USB_ID = re.compile(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", re.IGNORECASE)


class _RawInputDevice(ctypes.Structure):
    _fields_ = [("handle", wintypes.HANDLE), ("type", wintypes.DWORD)]


def local_hid_ids() -> set[tuple[int, int]]:
    """Return the (VID, PID) of every HID device plugged into this computer.

    Raises OSError if Windows will not say, so that a failed lookup is never
    mistaken for "the board is not here".
    """
    ids = set()
    for name in _device_names():
        match = _USB_ID.search(name)
        if match:
            ids.add((int(match[1], 16), int(match[2], 16)))
    return ids


def is_foreground(window: int) -> bool:
    """Whether this top-level window is the one receiving the keyboard."""
    get_foreground = ctypes.WinDLL("user32").GetForegroundWindow
    get_foreground.restype = wintypes.HWND
    return get_foreground() == window


def is_mouse_button_down() -> bool:
    """Whether the left, right or middle mouse button is physically down."""
    return _any_down(0x01, 0x02, 0x04)


def is_shift_down() -> bool:
    """Whether a Shift key is physically down."""
    return _any_down(0x10)


def _any_down(*virtual_keys: int) -> bool:
    get_state = ctypes.WinDLL("user32").GetAsyncKeyState
    get_state.restype = wintypes.SHORT
    return any(get_state(key) < 0 for key in virtual_keys)


def disable_input_methods() -> None:
    """Turn off input methods (IME) for this thread's windows.

    Tk reports text from an IME with character codes where key codes belong, so
    a typed full stop would be taken for Delete. Call before opening a window.
    """
    ctypes.WinDLL("imm32").ImmDisableIME(0)


def _device_names() -> list[str]:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_list = user32.GetRawInputDeviceList
    get_list.restype = wintypes.UINT
    get_info = user32.GetRawInputDeviceInfoW
    get_info.restype = wintypes.UINT
    get_info.argtypes = [
        wintypes.HANDLE,
        wintypes.UINT,
        wintypes.LPVOID,
        ctypes.POINTER(wintypes.UINT),
    ]

    item_size = ctypes.sizeof(_RawInputDevice)
    count = wintypes.UINT()
    if get_list(None, ctypes.byref(count), item_size) == _FAILED:
        raise ctypes.WinError(ctypes.get_last_error())
    count.value += 8  # room for devices plugged in since the count was taken
    devices = (_RawInputDevice * count.value)()
    found = get_list(devices, ctypes.byref(count), item_size)
    if found == _FAILED:
        raise ctypes.WinError(ctypes.get_last_error())

    names = []
    for device in devices[:found]:
        name = ctypes.create_unicode_buffer(1024)
        size = wintypes.UINT(len(name))
        result = get_info(device.handle, _RIDI_DEVICENAME, name, ctypes.byref(size))
        # A failure here means the device was unplugged a moment ago.
        if result != _FAILED:
            names.append(name.value)
    return names
