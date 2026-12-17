"""Tests for the questions asked of Windows. A failed lookup must never pass as "no"."""

import ctypes
import sys

import pytest

from ch9329_cli import windows

FAILED = 0xFFFFFFFF
BOARD = r"\\?\HID#VID_1A86&PID_E129&MI_00#x#{guid}"


def test_usb_ids_are_read_from_device_names(monkeypatch):
    names = [
        BOARD,
        r"\\?\HID#vid_1a86&pid_e129&mi_02&col01#x#{guid}",
        r"\\?\ACPI#LEN0071#x#{guid}",
    ]
    monkeypatch.setattr(windows, "_device_names", lambda: names)
    assert windows.local_hid_ids() == {(0x1A86, 0xE129)}


class Function:
    """A callable that accepts restype and argtypes, like a ctypes function."""

    def __init__(self, call):
        self._call = call

    def __call__(self, *args):
        return self._call(*args)


def fake_user32(monkeypatch, list_results, names=()):
    """Make GetRawInputDeviceList return each of list_results in turn."""
    results = iter(list_results)
    remaining = iter(names)

    def get_info(handle, command, buffer, size):
        name = next(remaining)
        if name is None:
            return FAILED
        buffer.value = name
        return len(name)

    class User32:
        GetRawInputDeviceList = Function(lambda *args: next(results))
        GetRawInputDeviceInfoW = Function(get_info)

    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: User32)


@pytest.mark.parametrize(
    ("states", "down"),
    [
        ({}, False),
        ({0x01: -32768}, True),
        ({0x02: -32768}, True),
        ({0x04: -32767}, True),
        ({0x01: 1, 0x02: 1, 0x04: 1}, False),  # pressed earlier, not down now
        ({0x41: -32768}, False),  # a key, not a button
    ],
)
def test_any_mouse_button_held_down_is_noticed(monkeypatch, states, down):
    class User32:
        GetAsyncKeyState = Function(lambda button: states.get(button, 0))

    monkeypatch.setattr(ctypes, "WinDLL", lambda *args: User32, raising=False)
    assert windows.is_mouse_button_down() is down


@pytest.mark.parametrize(
    ("states", "down"), [({}, False), ({0x10: -32768}, True), ({0x01: -32768}, False)]
)
def test_shift_held_down_is_noticed(monkeypatch, states, down):
    class User32:
        GetAsyncKeyState = Function(lambda key: states.get(key, 0))

    monkeypatch.setattr(ctypes, "WinDLL", lambda *args: User32, raising=False)
    assert windows.is_shift_down() is down


windows_only = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")


@windows_only
@pytest.mark.parametrize("results", [[FAILED], [0, FAILED]])
def test_a_failed_lookup_is_an_error(monkeypatch, results):
    fake_user32(monkeypatch, results)
    with pytest.raises(OSError):
        windows.local_hid_ids()


@windows_only
def test_a_device_unplugged_during_the_lookup_is_skipped(monkeypatch):
    fake_user32(monkeypatch, [0, 2], [None, BOARD])
    assert windows.local_hid_ids() == {(0x1A86, 0xE129)}


@windows_only
def test_the_real_lookup_runs():
    windows.local_hid_ids()
    assert not windows.is_foreground(-1)
    windows.is_mouse_button_down()
