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

## A key or button is stuck down

Unplug the board's USB plug from the other computer. That always clears it.

## The window says WAITING

The other computer or the board is not answering. Live mode tries again every second
and carries on by itself. If it stays that way, check that the other computer is on and
that the board is plugged in.

## Letters come out wrong

Both computers need a US keyboard layout, and Caps Lock should be off at the target.

## Starting over

Delete the `.venv` folder and follow the [README](../README.md#quick-start) again. If the
board's own settings are in doubt, compare `read-config` with `docs/config-backup.bin`.
This tool never changes them.
