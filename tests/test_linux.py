"""Tests for the question asked of Linux. A failed lookup must never pass as "no"."""

import errno
import sys
from pathlib import Path

import pytest

from ch9329_cli import linux


@pytest.fixture
def usb(tmp_path):
    """Look up the IDs in a pretend device list, on a pretend ordinary kernel."""
    devices = tmp_path / "devices"
    devices.mkdir()
    release = tmp_path / "osrelease"
    release.write_text("6.17.9-300.fc43.x86_64\n")
    return devices, lambda: linux.local_usb_ids(devices, release)


def plug_in(devices, name, vendor, product):
    (devices / name).mkdir()
    (devices / name / "idVendor").write_text(f"{vendor}\n")
    (devices / name / "idProduct").write_text(f"{product}\n")


def test_usb_ids_are_read_from_the_device_list(usb):
    devices, lookup = usb
    plug_in(devices, "usb1", "1d6b", "0002")  # the computer's own hub
    plug_in(devices, "1-2", "1a86", "e129")
    (devices / "1-2-interface").mkdir()  # the real name has a colon; no IDs inside
    assert lookup() == {(0x1D6B, 0x0002), (0x1A86, 0xE129)}


def test_a_device_unplugged_during_the_lookup_is_skipped(usb):
    devices, lookup = usb
    plug_in(devices, "usb1", "1d6b", "0002")
    (devices / "1-2").mkdir()
    (devices / "1-2" / "idVendor").write_text("1a86\n")  # its product ID is gone
    (devices / "stray-file").write_text("")
    assert lookup() == {(0x1D6B, 0x0002)}


@pytest.mark.parametrize(
    ("code", "skipped"),
    [(errno.ENODEV, True), (errno.EACCES, False), (errno.EIO, False)],
)
def test_only_a_device_that_is_gone_is_skipped(usb, monkeypatch, code, skipped):
    """Linux says "no such device" for one unplugged while it is being read."""
    devices, lookup = usb
    plug_in(devices, "usb1", "1d6b", "0002")
    plug_in(devices, "1-2", "1a86", "e129")
    read_text = Path.read_text

    def read(path, *args, **kwargs):
        if path.parent.name == "1-2":
            raise OSError(code, "pretend")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    if skipped:
        assert lookup() == {(0x1D6B, 0x0002)}
    else:
        with pytest.raises(OSError, match="pretend"):
            lookup()


def test_a_missing_device_list_is_an_error(usb):
    devices, lookup = usb
    devices.rmdir()
    with pytest.raises(OSError):
        lookup()


def test_an_empty_device_list_is_an_error(usb):
    devices, lookup = usb
    (devices / "usb1-interface").mkdir()
    with pytest.raises(OSError, match="no USB devices"):
        lookup()


def test_an_id_that_cannot_be_read_is_an_error(usb):
    devices, lookup = usb
    plug_in(devices, "usb1", "1d6b", "0002")
    plug_in(devices, "1-2", "what", "e129")
    with pytest.raises(OSError, match="1-2"):
        lookup()


@pytest.mark.parametrize(
    "kernel", ["6.6.87.2-microsoft-standard-WSL2", "4.4.0-19041-Microsoft"]
)
def test_inside_wsl_the_lookup_refuses(usb, tmp_path, kernel):
    """WSL lists only what Windows hands over, never what is in the computer."""
    devices, _ = usb
    plug_in(devices, "usb1", "1d6b", "0002")  # a hub that WSL made up
    release = tmp_path / "wsl"
    release.write_text(f"{kernel}\n")
    with pytest.raises(OSError, match="WSL"):
        linux.local_usb_ids(devices, release)


def test_a_kernel_that_cannot_be_named_is_an_error(usb, tmp_path):
    devices, _ = usb
    plug_in(devices, "usb1", "1d6b", "0002")
    with pytest.raises(OSError):
        linux.local_usb_ids(devices, tmp_path / "nowhere")


@pytest.mark.skipif(sys.platform != "linux", reason="needs Linux")
def test_the_real_lookup_answers_or_refuses():
    """Refusing is right where there is no USB, as on a test server, or in WSL."""
    try:
        ids = linux.local_usb_ids()
    except OSError:
        return
    assert ids and all(0 <= part <= 0xFFFF for found in ids for part in found)
