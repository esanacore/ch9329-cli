# ADR 0003: The live mode mouse uses positions on a pad

Status: Accepted

Date: 2026-12-17

## Relationships

- Extends: [ADR 0002](0002-live-mode-window.md)
- Supersedes: none
- Related: none

## Context

The chip can move the pointer by an offset or put it at a position. On the real
board, offsets came out 2 to 2.5 times too long because of pointer acceleration on
the target, while positions landed within 1 pixel.

Dragging needs a button to stay down, which the rest of this tool avoids.

## Decision

**A pad in the live window stands for the target's whole screen**, and the pointer
goes to the matching position. Offsets would have needed the mouse to be captured
in the window, with a key to free it, and would drift.

**Buttons may be held, and are let go in five cases:** on button-up, when the window
loses focus, when Windows says no button is physically down, when the board stops
answering or rejects something, and when live mode ends for any reason. The last two
are enforced in `device.py`, not in the window. A drag cut short is not resumed.

**Shift, Ctrl and Alt are held only along with a mouse button**, or for a single
scroll step. Ctrl+click needs the key down before the click and up after it, which
tapping cannot do. Plain movement never holds them. They are let go right
after the button, in the same five cases. Letting go of Ctrl first would turn a
copy into a move.

**Waiting movements are replaced by the newest one.** A mouse reports far more often
than 9600 baud can carry. Clicks are never merged.

## Consequences

- Each scroll step with Shift is a separate Shift press on the target. Windows
  offers Sticky Keys after five, so this may need to change. Not tested yet.
- The target's screen size is not needed, but a small pad gives coarse steps.
- If the target has several screens, only one can be reached.
- Programs that need relative movement, such as many games, will not work.
- If this program is killed outright during a drag, the button stays down until the
  board is unplugged.
