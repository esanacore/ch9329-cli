# ADR 0005: Live mode on Linux turns X11 events into Windows ones

Status: Accepted

Date: 2026-12-17

## Relationships

- Extends: [ADR 0002](0002-live-mode-window.md), [ADR 0003](0003-live-mode-mouse.md)
- Supersedes: none
- Related: none

## Context

Live mode was built on Windows. Its keys are Windows key codes, and it asks Windows about
the focus, the mouse buttons, Shift and the devices plugged in. The owner wants to use it
from Fedora.

Tk on Linux draws through X11, and on a Wayland desktop through XWayland. The same
actions arrive differently there:

- A key is named by what it types, not by which key it is.
- Before Tk 9.0.5, a held key is reported as let go and pressed again, over and over.
  Both events of a repeat carry the same time.
- Before Tk 8.7, the wheel is reported as mouse buttons 4 and 5.
- Alt has a different bit, and sideways scrolling is marked with the Shift bit.
- Tk offers no way to ask X11 which window has the focus or whether a button is down.

No Linux desktop was at hand, and nothing could be installed. All of this was read from
the source code of Tk 8.6 and 9.0, the X server, XWayland and GNOME's window manager.

## Decision

**Translate at the edge.** One small class per system in `live.py` turns each Tk event
into what Windows would have reported. The key, mouse and sending code is unchanged, so
its tests and everything confirmed by hand on Windows still hold. Chromium treats key
codes the same way.

**Keys go through a table** from X11's names to Windows key codes (`X11_KEYS` in
`keymap.py`). A name with no entry is reported in the window and not sent.

**A release is held back for 20 ms.** If a press of the same physical key with the same
time follows, it was a repeat. The physical key is told by X11's key code, because older
Tk can name a key differently when it is let go.

**The mouse buttons and Shift are followed from the events**, each of which says what was
held just before it. A pointer event with no button down lets go of a button whose
release never arrived, before the pointer is moved. Sideways scrolling is the case where
the Shift bit and the Shift key disagree.

**The Super key held with another key is sent as the Windows key**, but not with the mouse. Windows never passes
such a combo to a window, but a Linux desktop passes on the ones it has no use for.

**The focus is what Tk says.**

**The same-computer check reads `/sys/bus/usb/devices`.** A folder that is missing or
empty is an error, never "the board is not here". Inside WSL it refuses, because WSL
lists only the devices Windows hands over to it. WSL is told by the name of its kernel.

**A Tk that does not use X11 is refused.** Tk 9.2 can be built for Wayland, and what it
reports there is not known.

**Input methods stay on.** Turning them off makes older Tk take keypad digits for arrow
keys.

## Alternatives Considered

- **Qt, through PySide6.** It reports held keys, the wheel and modifiers the same way on
  every system, runs on Wayland without X11, and is the way to macOS. Not chosen now: it
  is a dependency of hundreds of megabytes for a tool that has one small one, the window
  and its tests would be written again, and what was confirmed by hand on Windows would
  have to be confirmed again. It would not change which shortcuts the desktop keeps, or
  the need to ask each system what is plugged in. Look at it again after the first trial
  on Fedora, or when macOS is wanted.
- **Separate window code for Linux.** The rules for keys and buttons would exist twice.
- **Reading the keyboard below the desktop** (evdev). It needs special rights and ignores
  which window has the focus, which is the main safety rule of live mode.

## Consequences

- When this was decided, none of it had run on a real Linux desktop. The first trial,
  with `scripts/try_window.py` and no board on Fedora 45 with Tk 9.0.4, matched what is
  written here for keys, held keys, Shift, Ctrl and Alt, clicks, drags, the wheel and
  Super + R. See "The live window on Fedora" in `docs/findings.md`.
- The desktop keeps its shortcuts. On GNOME that includes the Super key, Alt+Tab, Alt+F4
  and Print Screen.
- While the GNOME overview or switcher is open, the window probably hears nothing: no
  loss of focus and no key releases. It may go on saying LIVE. A key whose release was
  lost counts as a repeat the next time it is pressed, and may be dropped while the
  board is busy.
- A button release that never arrives is noticed at the next pointer event over the pad,
  or when the focus is lost, not before.
- With Tk 9, sideways scrolling while Shift is held passes as Shift + scroll.
- Keys outside the US layout are reported as unsupported, whatever layout this computer
  has. So is a character made with a dead key or the Compose key.
- In a virtual machine other than WSL, or in WSL with a kernel somebody built and named
  themselves, the check sees only what was handed to that machine. The docs warn against
  it; the tool cannot tell.
- Other X11 programs in the same session can see what is typed into the window.
- macOS is still not supported.
