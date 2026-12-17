# ch9329-cli

Read from and drive a CH9329 "Key & Mouse V5" board: a USB plug that looks like
a keyboard and mouse to one computer, controlled over a serial port by another.

> **Status:** every command works on the real board, with two gaps: `live` has not
> been used with a second computer yet, and middle click has not been tried. See
> [docs/findings.md](docs/findings.md).

```mermaid
flowchart LR
    A["Controller<br/>(runs this CLI)"] -- USB --> B["USB-TTL<br/>serial adapter"]
    B -- "TX, RX, GND" --> C["CH9329 board"]
    C -- "USB keyboard + mouse" --> D["Target computer"]
    D -- "5 V power" --> C
```

## Current Capabilities

| Command | What it does | Acts on the target? |
|---|---|---|
| `info` | Firmware version, USB state, lock LEDs | No |
| `read-config [--save FILE]` | Decode the config, back up the raw reply | No |
| `type 'text'` | Type text (US layout) | **Yes** |
| `key COMBO` | Press a combo such as `ctrl+alt+delete` | **Yes** |
| `mouse-move X Y [--screen WxH]` | Move by an offset, or to a position | **Yes** |
| `mouse-click [left\|right\|middle]` | Click where the pointer is | **Yes** |
| `live` | Pass your typing and mouse across as you use them (Windows) | **Yes** |

`info` and `read-config` are only harmless in protocol mode. In ASCII or
transparent mode the chip may type their bytes on the target, so check that the
CFG0 and CFG1 caps are off first.

It cannot write config, change USB IDs, reset, or factory reset. Those commands
are blocked in `device.py`.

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

<img src="docs/photos/kvm-board-bottom-silkscreen.jpg" width="480" alt="Bottom of the board, showing the jumper and serial pin labels">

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

## Quick Start

Needs Python 3.10+. Developed on Windows 11; macOS and Linux should work but are
untested.

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m serial.tools.list_ports -v     # find the adapter's COM port
ch9329 --port COM5 info
ch9329 --port COM5 read-config --save docs/config-backup.bin
```

If activation says running scripts is disabled, run
`Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate again before
continuing.

<details>
<summary>macOS and Linux</summary>

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m serial.tools.list_ports -v     # e.g. /dev/ttyUSB0 or /dev/cu.usbserial-*
ch9329 --port /dev/ttyUSB0 info
```

On Linux you may need to join the `dialout` group to open the port.

</details>

## Sending keys and clicks

> **If the board is plugged into the computer you are typing on, the keystrokes
> go to whichever window has focus, including this terminal.**

Except for [live mode](#live-mode), every command that acts on the target checks
that the board answers, asks you to type `go`, then counts down 5 seconds so you can click into Notepad.

```powershell
ch9329 --port COM5 type 'Hello'
ch9329 --port COM5 key ctrl+a
ch9329 --port COM5 mouse-move 100 -50                      # right 100, up 50
ch9329 --port COM5 mouse-move 960 540 --screen 1920x1080   # to a position
ch9329 --port COM5 mouse-click right
```

- `--yes` skips the `go` prompt but keeps the countdown. `--delay N` changes it.
- Put text in single quotes. Inside double quotes, PowerShell replaces `$` and
  backticks before the tool sees them.
- Relative moves are not pixel-exact: the target's pointer speed and acceleration
  change the distance. On the test laptop, 200 became 400 to 500. Use `--screen`
  to aim at a position; it landed within 1 pixel there.
- The target must use a US keyboard layout, with Caps Lock off.
- In combos, letters ignore case (`Ctrl+A` is `ctrl+a`), and the + key is `plus`.
- Every press is followed by a release, even after an error or Ctrl+C. If the
  release is not confirmed, the tool says so: unplug the board's USB.

## Live mode

Use the other computer as if its keyboard and mouse were in front of you:

```powershell
ch9329 --port COM5 live
```

A window opens and starts at once, with no `go` prompt. While it says **LIVE**,
your keys go to the other computer. The large dark area stands for its screen:
point, click, drag and scroll there. Make the window bigger for finer control.

Click any other window to pause (anything already typed is still sent), and click
this one to carry on. Close it, or press Alt+F4, to stop.

- **The board must be in a different computer.** In the same one, every key would
  come back and be sent again, so `live` checks before each action and refuses.
- **Some keys have buttons**, because Windows here keeps them for itself: the Windows
  key, Alt+Tab, Print Screen, Ctrl+Shift+Esc (Task Manager) and Ctrl+Alt+Delete.
- **For shortcuts such as Win+R**, click **Win + next key**, then press R. Hold Shift
  as well for Win+Shift+S. Clicking the button again cancels it.
- **Type clipboard** types the text you copied here, at roughly 10 to 15 characters
  a second (calculated, not measured). It replaces a paste, which cannot cross over.
  Each line break presses Enter, so look before you send it to a terminal. Click
  **Stop typing** to stop. It types nothing at all if the text has characters a US
  keyboard lacks.
- **If the other computer restarts or the board stops answering**, the window says
  **WAITING** and tries again every second. The key or mouse action that was under way,
  anything still waiting to go out, and what you type meanwhile are dropped. A
  clipboard text is cut off, and the window says roughly how much is missing.
  Not tried with a real restart yet.
- **To see how the board behaves**, add `--log board.log`. It notes the time whenever
  the board starts to answer differently. It never holds keys, text or positions.
- **Keys are tapped, not held.** Holding a key repeats it, but games and shortcuts
  that need a key kept down will not work. Nor will Shift, Ctrl or Alt alone.
- **Shift, Ctrl and Alt do work with clicking, dragging and scrolling.** The target
  sees them held until you let go of the button. For scrolling, they are pressed
  again for every step, so Shift + scroll may bring up the Sticky Keys prompt on a
  Windows target.
- **The mouse covers one screen**, probably the main one if the target has several.
  Sideways scrolling is not passed on.
- Both computers need a US layout. Letter case follows the target's Caps Lock, except
  with Type clipboard, which allows for it. The window says when it is on.
- It needs Tk, which the standard Python installer for Windows includes.

## Troubleshooting

| Message | Likely cause |
|---|---|
| `no reply from the board` | No USB power, TX/RX swapped, a CFG cap fitted, or wrong baud |
| `our own command came back` | TX and RX are shorted together |
| `reply is not a CH9329 frame` | Wrong port, wrong baud, or a different chip. Raw bytes are shown |

## Test

```powershell
python -m pytest
```

No hardware is needed. Expected frames come from WCH's document.

## Project Structure

```text
ch9329_cli/
├── protocol.py   ← frames: build, check, decode (no I/O)
├── keymap.py     ← US layout and key names (no I/O)
├── device.py     ← serial exchange, command allowlist, always-release
├── live.py       ← live mode: window, keys, mouse, sending queue
├── windows.py    ← asks Windows about devices, focus and buttons
└── cli.py        ← commands, warnings, confirmation
scripts/enumerate-usb.ps1   ← lists USB/HID devices and serial ports
tests/                      ← unit tests plus a simulated chip
docs/findings.md            ← confirmed facts versus assumptions
docs/photos/                ← top and bottom of the board
docs/adr/                   ← why it is built this way
```

## License

[MIT](LICENSE)
