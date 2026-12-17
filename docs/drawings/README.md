# Drawings

![Two figures in the manner of an antique patent drawing: the board between two computers, and the path of a key press](plate.svg)

A decorative plate. It is not a patent or a patent application.

## Key

| No. | Part |
| --- | --- |
| 10 | Your computer, which runs the tool |
| 12 | USB serial adapter |
| 14 | Three wires: TX, RX and GND. The fourth pin, +5V, stays unconnected |
| 16 | CH9329 board |
| 18 | Its USB plug, which goes into the other computer |
| 20 | The chip |
| 22 | Four rows of jumper pins, with no caps fitted |
| 24 | The other computer |
| 26 | Queue: key presses wait their turn (live mode) |
| 28 | Gate: closes if the board is in your own computer (live mode) |
| 30 | Press: one key goes down |
| 32 | Release: the spring always lets it up again |
| 34 | Check: every reply is weighed, and a strange one stops the tool |

## How it is made

`plate.svg` is edited by hand. Open it in a browser to check a change, then run:

```bash
bash constitution/scripts/check_drawings.sh .
```

The board is a bought part and this project has no CAD, so there is no dimensioned
drawing set. Photos are in [../photos](../photos).
