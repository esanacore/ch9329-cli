# ch9329-cli

<!-- CONSTITUTION_START -->
[![Eric's Engineering Constitution](https://img.shields.io/badge/Eric's%20Engineering%20Constitution-Adopted-blue)](https://github.com/esanacore/engineering-constitution)
<!-- CONSTITUTION_END -->

Type and click on one computer from another, through a CH9329 "Key & Mouse V5"
board: a USB plug that looks like an ordinary keyboard and mouse. It is the keyboard
and mouse half of a do-it-yourself KVM, for people comfortable with a few wires.

**[See the demo](demo.html)** (download it and open it in a browser) ·
**[See the plate](docs/drawings/README.md)**

> **Status:** version 0.1.0, not released yet. Every command works on the real board,
> with two gaps: `live` has not been used with a second computer yet, and middle click
> has not been tried. See [docs/findings.md](docs/findings.md).

<img src="docs/diagrams/overview.svg" width="230" alt="Your computer connects by USB to a serial adapter, then by TX, RX and GND to the board, which plugs into the other computer as a keyboard and mouse">

## Current Capabilities

| Command | What it does | Acts on the target? |
|---|---|---|
| `info` | Firmware version, USB state, lock LEDs | No |
| `read-config [--save FILE]` | Decode the config, back up the raw reply | No |
| `type 'text'` | Type text (US layout) | **Yes** |
| `key COMBO` | Press a combo such as `ctrl+alt+delete` | **Yes** |
| `mouse-move X Y [--screen WxH]` | Move by an offset, or to a position | **Yes** |
| `mouse-click [left\|right\|middle]` | Click where the pointer is | **Yes** |
| `live [--log FILE]` | Pass your typing and mouse across as you use them (Windows, Linux) | **Yes** |

`info` and `read-config` are only harmless with the CFG0 and CFG1 jumper caps off.
Otherwise the chip may type their bytes on the target.

Every press is followed by a release, even after an error or Ctrl+C.

It cannot write config, change USB IDs, reset, or factory reset. Those commands
are blocked in `device.py`.

## Before you connect anything

- **Connect only TX, RX and GND.** Leave the adapter's 5 V and 3V3 pins unconnected,
  because the board gets its power from its USB plug.
- **Use 3.3 V logic on the adapter's TX**, if it has a choice. 5 V could damage the chip.
- **Check that the adapter's RX pin tolerates 5 V.**
- **Leave all four jumper caps off.**
- **If the board is plugged into the computer you are typing on, the keystrokes go to
  whichever window has focus.**

[docs/SETUP.md](docs/SETUP.md) has the wiring table, the jumpers and the reasons.

## Quick Start

Needs Python 3.10 or newer. Supported on Windows 11, where it is developed and used.
On Linux the tests pass, but it has not been used with a board, and the `live` window
has not been opened on a real Linux desktop yet. macOS is untested, and `live` does not
run there.

<details open>
<summary>Windows (PowerShell)</summary>

```powershell
git clone --recurse-submodules https://github.com/esanacore/ch9329-cli.git
cd ch9329-cli
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m serial.tools.list_ports -v     # find the adapter's COM port
ch9329 --port COM5 info
```

</details>

<details>
<summary>macOS (zsh)</summary>

```bash
git clone --recurse-submodules https://github.com/esanacore/ch9329-cli.git
cd ch9329-cli
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m serial.tools.list_ports -v     # e.g. /dev/cu.usbserial-0001
ch9329 --port /dev/cu.usbserial-0001 info
```

</details>

<details>
<summary>Linux (bash)</summary>

```bash
git clone --recurse-submodules https://github.com/esanacore/ch9329-cli.git
cd ch9329-cli
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m serial.tools.list_ports -v     # e.g. /dev/ttyUSB0
ch9329 --port /dev/ttyUSB0 info
```

To open the port, join the `dialout` group with `sudo usermod -aG dialout $USER`, then
log out and in again. `live` also needs Tk: `sudo dnf install python3-tkinter` on Fedora,
`sudo apt install python3-tk` on Debian and Ubuntu.

</details>

Then read [docs/COMMAND_REFERENCE.md](docs/COMMAND_REFERENCE.md) for sending keys and
for live mode.

## Test

The same on every platform, with the virtual environment active. No hardware is
needed: a simulated chip answers, and expected frames come from WCH's document.

```bash
python -m pytest
```

Checks on GitHub run the tests on Windows and Linux, not on macOS.

## Project Structure

<details>
<summary>Full project structure</summary>

```text
ch9329_cli/
├── protocol.py   ← frames: build, check, decode (no I/O)
├── keymap.py     ← US layout and key names (no I/O)
├── device.py     ← serial exchange, command allowlist, always-release
├── windows.py    ← asks Windows about devices, focus and buttons
├── linux.py      ← asks Linux which USB devices are plugged in
├── live.py       ← live mode: window, keys, mouse, sending queue
└── cli.py        ← commands, warnings, confirmation
tests/            ← unit tests, a simulated chip, checks on the docs
scripts/          ← environment check, demo builder, USB listing
docs/             ← everything below, plus board photos and drawings
wiki/             ← the landing page for the GitHub wiki
demo.html         ← the simulated demo
constitution/     ← shared engineering rules (Git submodule, read-only)
```

</details>

## More

| Read | For |
|---|---|
| [docs/SETUP.md](docs/SETUP.md) | Wiring, jumpers, installing |
| [docs/COMMAND_REFERENCE.md](docs/COMMAND_REFERENCE.md) | Every command, and live mode |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Error messages and stuck keys |
| [docs/findings.md](docs/findings.md) | Confirmed facts versus assumptions |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How it is built, and [why](docs/adr/README.md) |
| [TODO.md](TODO.md), [CHANGELOG.md](CHANGELOG.md) | What is next, and what changed |
| [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md), [AGENTS.md](AGENTS.md) | Working on it, with or without an AI agent |

## License

[MIT](LICENSE)
