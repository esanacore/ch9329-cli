# Troubleshooting

## Messages

| Message | Likely cause |
|---|---|
| `no reply from the board` | No USB power, TX/RX swapped, a CFG cap fitted, or wrong baud |
| `our own command came back` | TX and RX are shorted together |
| `reply is not a CH9329 frame` | Wrong port, wrong baud, or a different chip. Raw bytes are shown |
| `the release was not confirmed` | A key or button may be stuck down. See below |
| `cancelled, nothing was sent` | You did not type `go` |
| `Caps Lock is on at the target` | Turn it off there, then try again |
| `the board's USB plug is in this computer` | `live` needs the board in a different computer |
| `live mode needs Tk` | Linux packages Tk separately. The message names the package |
| `the live window could not be opened` | No desktop session, for example over SSH or in a container |
| `no USB devices are listed`, or an error naming `/sys/bus/usb/devices` | Linux will not say what is plugged in, as in some containers. `live` refuses, because it cannot rule out that the board is here |
| `inside WSL, Linux cannot see what is plugged into this computer` | WSL lists only what Windows hands over to it. Run `live` from Windows itself |
| `Permission denied` on `/dev/ttyUSB0` | Join the `dialout` group, then log out and in again. See [SETUP.md](SETUP.md) |

## A key or button is stuck down

Unplug the board's USB plug from the other computer. That always clears it.

## The window says WAITING

The other computer or the board is not answering. Live mode tries again every second
and carries on by itself. If it stays that way, check that the other computer is on and
that the board is plugged in.

## On Linux, keys are missing or out of order

Live mode has not been tried on a real Linux desktop yet, so tell us what you see. First
run `python scripts/try_window.py`, which shows what each key would send without a board.

- A shortcut your desktop uses itself never reaches the window. Use the buttons.
- If the window says LIVE but nothing arrives, click another window and then this one.
  A click on the dark area alone would be sent to the other computer.
- An input method may be taking keys. Start with `XMODIFIERS=@im=none` in front of the
  command.

## Letters come out wrong

Both computers need a US keyboard layout, and Caps Lock should be off at the target.

## Starting over

Delete the `.venv` folder and follow the [README](../README.md#quick-start) again. If the
board's own settings are in doubt, compare `read-config` with `docs/config-backup.bin`.
This tool never changes them.
