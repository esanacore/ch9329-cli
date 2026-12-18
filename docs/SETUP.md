# Setup

## Supported Platforms

- **Windows 11:** developed and used here. Checks on GitHub run the tests too.
- **Linux:** the tests pass here, and checks on GitHub run them too. Not used with a
  board yet, and the `live` window has not been opened on a real Linux desktop.
- **macOS:** should work, but untested. `live` does not run there.

## Install

The [README](../README.md#quick-start) has the commands for each platform. You need:

- Python 3.10 or newer. Development uses the version in `.python-version`.
- Git. Use `--recurse-submodules` when cloning, or run `git submodule update --init`
  afterwards, so that the `constitution/` folder is filled.

If PowerShell says running scripts is disabled, run
`Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate again before continuing.

On Linux, two more things:

- **Tk, for `live`.** It is a separate package: `sudo dnf install python3-tkinter` on
  Fedora, `sudo apt install python3-tk` on Debian and Ubuntu. It belongs to the system's
  Python, so make the virtual environment with that one (`python3 -m venv .venv`).
- **Permission to open the serial port.** The port belongs to the `dialout` group. Run
  `sudo usermod -aG dialout $USER`, then log out and in again.

## Verify Prerequisites

The same on every platform. It names anything that is missing and how to get it.

```bash
python scripts/doctor.py
```

To see the live window before any board is connected, run `python scripts/try_window.py`.
For a full trial, `python scripts/guided_trial.py` walks through it one step at a time and
saves the results under `private/trials/`.
It opens no serial port, and prints what each key and mouse action would send.

## Wiring

| Adapter | Board |
|---|---|
| TX | RX |
| RX | TX |
| GND | GND |
| 5V / 3V3 | **leave unconnected** |

- The board gets its power from its USB plug. Connecting the adapter's 5 V as
  well would tie two power supplies together.
- **Check the adapter's RX pin tolerates 5 V.** A CH9329 powered at 5 V drives
  TX to about 4.6 V or more. If you are unsure, plug in only the board's USB,
  measure board TX to GND with a multimeter, and use a voltage divider if it
  reads above what the adapter allows.
- **Use 3.3 V logic on the adapter's TX**, if it has a choice. The board's RX
  accepts it (it needs at least 2.4 V). 5 V logic could damage the chip if the
  board runs it at 3.3 V.

## Jumpers

No cap means high (1). A cap means low (0). The chip reads them at power-on, so
replug the USB after a change. **For this tool, leave all four caps off.**

The names are only printed on the bottom. With the top facing you and the USB plug
pointing up, the rows from top to bottom are MODE0, MODE1, CFG0, CFG1. A cap goes
across a row, joining that pin to the GND pin at the board's edge.

<img src="photos/kvm-board-bottom-silkscreen.jpg" width="480" alt="Bottom of the board, showing the jumper and serial pin labels">

| MODE1 | MODE0 | The target sees |
|---|---|---|
| 1 | 1 | Keyboard + mouse + custom HID (default) |
| 1 | 0 | Keyboard only, no media keys |
| 0 | 1 | Keyboard + mouse (WCH suggests this for Linux, macOS, Android) |
| 0 | 0 | Custom HID only |

| CFG1 | CFG0 | Serial mode |
|---|---|---|
| 1 | 1 | Protocol frames (default, **required by this tool**) |
| 1 | 0 | ASCII |
| 0 | 1 | Transparent |

Shorting the separate reset pads for over 3 seconds restores factory settings.

## First Run

**Check that the CFG0 and CFG1 caps are off first.** `info` and `read-config` are only
harmless in protocol mode. In ASCII or transparent mode the chip may type their bytes
on the target.

With the board wired and its USB plug in a powered computer:

```powershell
ch9329 --port COM5 info
ch9329 --port COM5 read-config --save my-config-backup.bin
```

On macOS and Linux, only the port name differs, for example `/dev/ttyUSB0`.
