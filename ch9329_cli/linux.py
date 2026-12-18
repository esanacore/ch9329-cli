"""The one question live mode has to ask Linux itself."""

import errno
from pathlib import Path

USB_DEVICES = Path("/sys/bus/usb/devices")
KERNEL_RELEASE = Path("/proc/sys/kernel/osrelease")

# What reading an ID fails with when there is no device to read it from.
GONE = (errno.ENOENT, errno.ENOTDIR, errno.ENODEV)


def local_usb_ids(
    devices: Path = USB_DEVICES, release: Path = KERNEL_RELEASE
) -> set[tuple[int, int]]:
    """Return the (vendor, product) of every USB device plugged into this computer.

    Raises OSError if Linux will not say or cannot know, so that a failed lookup
    is never mistaken for "the board is not here".
    """
    # WSL is Linux inside a Windows computer. It lists only what Windows hands
    # over to it, so the board could be in this computer without a trace.
    if "microsoft" in release.read_text().lower():
        raise OSError(
            "inside WSL, Linux cannot see what is plugged into this computer. "
            "Run live mode from Windows itself"
        )
    ids = set()
    for device in devices.iterdir():
        try:
            vendor = (device / "idVendor").read_text()
            product = (device / "idProduct").read_text()
        except OSError as error:
            if error.errno not in GONE:
                raise
            continue  # an interface, not a device, or unplugged a moment ago
        try:
            ids.add((int(vendor, 16), int(product, 16)))
        except ValueError:
            raise OSError(f"cannot read the USB ID of {device.name}") from None
    if not ids:
        # Every computer with USB lists at least its own hubs.
        raise OSError(f"no USB devices are listed in {devices}")
    return ids
