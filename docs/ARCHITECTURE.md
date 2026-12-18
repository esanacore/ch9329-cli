# Architecture

## System Overview

A command line tool that drives one CH9329 board over a serial port. The board turns
what it receives into USB keyboard and mouse input for the computer it is plugged into,
called the target. There is no server, network access or stored state.

## Component Diagram

```mermaid
flowchart TD
    cli["cli.py<br/>commands, warnings"] --> live["live.py<br/>window, sending queue"]
    cli --> device
    cli --> windows["windows.py<br/>device list, focus"]
    cli --> linux["linux.py<br/>device list"]
    live --> device["device.py<br/>exchange, allowlist, release"]
    live --> windows
    device --> protocol["protocol.py<br/>frames"]
    device --> keymap["keymap.py<br/>US layout"]
    device -- pyserial --> board["CH9329 board"]
```

`cli.py` and `live.py` also use `protocol.py` and `keymap.py` directly.

The live window is written for Windows key codes and events. On Linux, `live.py` turns
each X11 event into what Windows would have reported, before anything else sees it
([ADR 0005](adr/0005-live-mode-on-linux.md)).

## Data Flow

1. A command, or a key pressed in the live window, becomes key codes (`keymap.py`).
2. `device.py` wraps them in a frame, sends it, and checks the reply.
3. It sends the release, and checks that reply too.

In live mode, actions wait in a queue that one thread sends from. Before each one it
checks that the board is not in this computer.

| Data | Level | Where it goes |
|---|---|---|
| Typed text, clipboard, pointer positions | Confidential (may hold a password) | The serial cable. This tool never saves or logs it, but your shell may keep a `type` command in its history |
| `--log` file | Internal | A file the user names. Times and reply codes only |
| Config backup | Public | A file the user names. Factory settings, no serial number |

## Key Technologies

Python 3.10+, [pyserial](OTS_SOFTWARE.md), and Tk for the live window. On Linux, Tk
draws through X11, which a Wayland desktop provides as XWayland.

## Module Layers

Each module may only import the ones listed. `tests/test_project.py` checks this table
against the code. The constitution's own checker works on folders, and this package is
a handful of files.

| Module | May import |
|---|---|
| `protocol` | — |
| `keymap` | — |
| `windows` | — |
| `linux` | — |
| `device` | `protocol`, `keymap` |
| `live` | `protocol`, `keymap`, `windows`, `device` |
| `cli` | `protocol`, `keymap`, `windows`, `linux`, `device`, `live` |

`protocol` and `keymap` do no input or output at all, so they can be tested exactly.

## Decisions

See [adr/README.md](adr/README.md).
