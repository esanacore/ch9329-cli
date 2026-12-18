# ADR 0002: Live mode uses its own window and taps keys

Status: Accepted

Date: 2026-12-17

## Relationships

- Extends: none
- Supersedes: none
- Related: [ADR 0003](0003-live-mode-mouse.md)

## Context

Live mode passes typing to the target as it happens. It has to see each key as it
is pressed, and it must never leave a key stuck down on the target.

## Decision

**Read keys in a small Tk window, not in the terminal.** Windows Terminal acts on
some keys itself. The worst is Ctrl+V, which would type the clipboard into the
target. A window also makes it clear when keys go across: it only receives them while it has focus.
A system-wide keyboard hook was rejected because it would see keys meant for other
programs.

**Send each key as a press and release, never held.** Windows can take the focus
away mid-press (Alt+Tab, Win+L), and the window is then never told that the key was
let go.

**Refuse to run if the board is in the same computer.** A sent key would come back
as a new key press and be sent again, without end. The board's USB ID, read from
its config, is looked up in the Windows device list when an action is queued and
again right before it is sent. If the lookup fails, nothing is sent.

**Wait for a board that stops answering.** A restart of the target is a normal part
of using it. Live mode asks for the board's status every second while it waits, and
lets go of every key and button before it carries on. Actions made meanwhile are
dropped, because the screen they were meant for is gone. It still stops for a reply
that makes no sense, an unplugged adapter, or five rejections in a row while the
target is there. It also asks after a second without any action, so that the window
does not say LIVE when the target is gone.

## Consequences

- Written for Windows first, because the key codes and the device lookup are.
  [ADR 0005](0005-live-mode-on-linux.md) adds Linux.
- Keys that must be kept down do not work, and neither does a modifier
  alone. Keys that Windows keeps for itself have buttons instead.
- Repeats the board cannot keep up with are dropped, so a held Backspace stops
  when it is let go. Separate key presses are always kept, so a fast burst can
  still be going out just after the focus moves. The window says so.
- Input methods (IME) are turned off in the window, because Tk mixes their
  characters up with key codes.
- Another CH9329 plugged into this computer also makes live mode refuse.
