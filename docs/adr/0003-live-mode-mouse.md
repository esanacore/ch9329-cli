# ADR 0003: The live mode mouse uses positions on a pad

Status: Accepted (2026-12-17)

## Context

The chip can move the pointer by an offset or put it at a position. On the real
board, offsets came out 2 to 2.5 times too long because of pointer acceleration on
the target, while positions landed within 1 pixel.

Dragging needs a button to stay down, which the rest of this tool avoids.

## Decision

**A pad in the live window stands for the target's whole screen**, and the pointer
goes to the matching position. Offsets would have needed the mouse to be captured
in the window, with a key to free it, and would drift.

**Buttons may be held, and are let go in four cases:** on button-up, when the window
loses focus, when Windows says no button is physically down, and when live mode
ends for any reason. The last one is enforced in `device.py`, not in the window.

**Waiting movements are replaced by the newest one.** A mouse reports far more often
than 9600 baud can carry. Clicks are never merged.

## Consequences

- The target's screen size is not needed, but a small pad gives coarse steps.
- If the target has several screens, only one can be reached.
- Programs that need relative movement, such as many games, will not work.
- If this program is killed outright during a drag, the button stays down until the
  board is unplugged.
