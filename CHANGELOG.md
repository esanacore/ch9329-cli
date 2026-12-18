# Changelog

## Unreleased

### Added

- CLI: `info`, `read-config`, `type`, `key`, `mouse-move`, `mouse-click`.
- Strict reply checking that shows the raw bytes of anything unexpected.
- Guaranteed key and button release after errors and Ctrl+C.
- `scripts/enumerate-usb.ps1` to record USB devices and serial ports.
- Tests against a simulated chip, README, findings, and ADR 0001.
- MIT license.
- `live`: pass typing and mouse use to the other computer, with buttons
  for the keys Windows keeps for itself. Shift, Ctrl and Alt work with clicks,
  drags and scrolling.
- `live`: type the clipboard, wait for a target that restarts, and show its Caps Lock.
- `live --log`: note when the board starts to answer differently, without any keys.
- Board photos, and the jumper pin layout in the README.
- Eric's Engineering Constitution as a submodule, with its checks on GitHub.
- A demo page, a drawn plate, requirements with traced tests, and a threat model.
- `scripts/doctor.py` names anything missing from your setup.
- `live` on Linux, in an X11 window (XWayland on a Wayland desktop). Written from the
  source code of Tk and the X server, and not tried on a real Linux desktop yet.
- `scripts/try_window.py` opens the live window with no board and prints what each key
  and mouse action would send.

### Changed

- The README is shorter. Wiring and jumpers moved to `docs/SETUP.md`, and sending keys
  and live mode to `docs/COMMAND_REFERENCE.md`.
- The version number comes from the `VERSION` file.
