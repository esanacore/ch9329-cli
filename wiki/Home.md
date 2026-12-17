# ch9329-cli

Type and click on one computer from another, through a small USB board that looks like
an ordinary keyboard and mouse. It is for people building their own KVM who are
comfortable with three wires and a command line.

The current version is 0.1.0, which is not released yet.

## Getting started

1. Read [Setup](https://github.com/esanacore/ch9329-cli/blob/main/docs/SETUP.md) before
   connecting anything. It covers the wiring and the jumpers.
2. Install it with the
   [Quick Start](https://github.com/esanacore/ch9329-cli#quick-start).
3. With no jumper caps fitted, try `info`, which only asks the board how it is.

## How it works

Your computer talks to the board over a serial adapter. The board passes the keys and
clicks on as a USB keyboard and mouse. The tool lets go of every key after pressing it,
and stops if a reply looks wrong.
[Architecture](https://github.com/esanacore/ch9329-cli/blob/main/docs/ARCHITECTURE.md)
has the details.

## Where things live

| Folder | Holds |
|---|---|
| `ch9329_cli/` | The tool |
| `tests/` | The tests, with a simulated chip |
| `docs/` | Setup, commands, findings, decisions and drawings |
| `scripts/` | Environment check, demo builder, USB listing |

## See also

- [Every command, and live mode](https://github.com/esanacore/ch9329-cli/blob/main/docs/COMMAND_REFERENCE.md)
- [Troubleshooting](https://github.com/esanacore/ch9329-cli/blob/main/docs/TROUBLESHOOTING.md)
- [What is confirmed on real hardware](https://github.com/esanacore/ch9329-cli/blob/main/docs/findings.md)

These pages are written in the repository's `wiki/` folder and copied here. Edit them
there.
