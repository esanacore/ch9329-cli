# Session: Live mode on Linux

- **Date:** 2026-12-17
- **Agent:** Claude Code (Claude Fable 5.2)
- **Branch / PR:** `main`, no pull request
- **Topics:** Linux, Fedora, live mode, X11, XWayland, Wayland, Tk, tkinter, key repeat, mouse wheel, Qt, PySide6, sysfs, dialout, try_window
- **Related:** [ADR 0005](../adr/0005-live-mode-on-linux.md), NFR-009, GAP-005, [the first session](2026-12-17-adopt-the-constitution.md)

## Request

The owner will carry on from a Fedora computer, and asked to make sure the tool is fully
supported on Linux first. During the work they asked whether moving to Qt would make it
more portable.

## Context

- Every command except `live` already ran on Linux in the tests. `live` and its
  same-computer check were Windows only.
- No Linux desktop was at hand. The disk was full, so nothing could be installed to
  open a real X11 window. WSL here has no Tk.
- Because of that, how Tk behaves on X11 was read from source code by a group of
  research agents, and each answer was checked by a second agent.

## Decisions

- **Agent:** keep the live window in Tk and turn X11 events into what Windows reports,
  at the edge. The tested key and mouse code is unchanged. Reasons and the alternatives
  are in ADR 0005.
- **Agent, awaiting the owner:** not Qt for now. It would add a large dependency and a
  rewrite of the window, and would not change what the desktop keeps for itself. Look
  again after the first trial on Fedora. The owner has not answered yet.
- **Agent:** a missing or empty USB device list on Linux refuses live mode, because it
  cannot rule out that the board is in this computer.
- **Agent:** refuse a Tk that does not use X11, and leave input methods on.
- **Agent:** refuse inside WSL. A review showed that WSL lists the devices Windows hands
  over to it, so the check would have passed with the board in the same computer.

## Discoveries

- Tk on Linux is always X11, also on Wayland. Tk 9.2 will be buildable for Wayland.
- Fedora 43 and later use Tk 9.0 with the system Python; 41 and 42 use 8.6. Tk is the
  separate package `python3-tkinter`.
- Before Tk 9.0.5 a held key arrives as release and press with the same time, and a key
  can have a different name when it is let go. Follow keys by X11 key code.
- Before Tk 8.7 the wheel arrives as buttons 4 and 5. Sideways scrolling arrives as the
  same events with the Shift bit flipped (8.6) or set (9.0).
- While the GNOME overview is open, an X11 window probably gets no loss of focus and no
  key releases.
- Serial ports on Fedora belong to `dialout`. ModemManager and brltty should leave a
  plain serial adapter alone there.
- `git archive` applies Windows line endings when `core.autocrlf` is on. Add
  `-c core.autocrlf=false` when sending a tree to WSL.
- The demo builder must not depend on whether Tk is installed. The Linux run caught it.
- A test that changes a file and puts it back within a second can leave Python's cached
  copy of the changed file behind. Run such tests with `python -B`.
- The review also found: Super held with a key came through as the bare key, a
  character made with a dead key was mistaken for the one before it, and a test that
  would have failed on a server without USB. All fixed.

## Outcome

- `live` is allowed on Linux, with its own device lookup (`linux.py`), a key table
  (`X11_KEYS`), and the X11 handling in `live.py`.
- `scripts/try_window.py` opens the window with no board and prints what would be sent.
- Tests pass on Windows (455, 99% coverage) and in WSL (452 and 4 skipped, 97%), with
  the fake window fed X11 events.
- **Not done:** the window has never been opened on a real Linux desktop, and Linux has
  not been used with a board. Python 3.10 was not run locally this time; the checks on
  GitHub do.

## Open Questions

- Does the window behave on Fedora as the source code says? The Testing list in
  `TODO.md` is the trial.
- Qt or Tk in the long run, once that trial is done.
