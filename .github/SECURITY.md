# Security

This project follows the [constitution's security standards](../constitution/SECURITY.md).

## Reporting a problem

Open an [issue](https://github.com/esanacore/ch9329-cli/issues) that says you found a
security problem, **without the details**, and the maintainer will arrange a private way
to send them. Only the newest version is supported.

## What this tool can do

It types and clicks on another computer with the same power as a person at its keyboard.
Use it only on computers you own or are allowed to control. The target sees an ordinary
USB keyboard and mouse. This project does nothing to hide the board, and will not change
its USB IDs.

## Threat model

Reviewed 2026-12-17. What matters here: control of the target, and whatever is typed,
which may include passwords.

| What could go wrong | What limits it |
|---|---|
| Keys go to the wrong computer, or come back without end | A warning and a typed `go`. `live` checks that the board is not in this computer before every action, from the device list of Windows or Linux. If the list cannot be read, or inside WSL, it refuses. In a virtual machine it only sees what was handed to that machine, so do not run `live` in one on the computer that holds the board |
| A key or button stays down | A release after every press, retried, and reported if it is not confirmed |
| A faulty or different device sends strange replies | Every reply is checked for header, length and checksum. A strange one stops the tool |
| Typed text leaks | No network access. The log holds only times and reply codes. Your shell may keep a `type` command in its history, so do not put passwords there. The serial cable is not encrypted, so anyone who can tap it can read it |
| Another program on this computer reads what you type into the live window | Not prevented. On Linux it is an X11 window, and X11 lets other X11 programs in your session see keys |
| The clipboard holds something unexpected | Clipboard text is typed only on a click. Each line break presses Enter, which the docs warn about |
| A command damages the board | Commands that write config or reset are blocked in `device.py` |
| A dependency or GitHub Action is compromised | One runtime dependency. Actions are pinned by commit, with a read-only token except for publishing the wiki |

Anyone who can open the serial port can type on the target. The tool cannot prevent that.

## Privacy

This repository is public. Serial numbers, full device listings, email addresses and
local user paths are never committed. Full captures stay in `private/`, which git ignores.
