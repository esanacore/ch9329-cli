# Session: First trial of the live window on Fedora

- **Date:** 2026-12-17
- **Agent:** Claude Code (Claude Fable 5.2)
- **Branch / PR:** `main`, no pull request
- **Topics:** Linux, Fedora, live mode, try_window, XWayland, Wayland, GNOME, Tk 9.0.4, key repeat, mouse wheel, GAP-005
- **Related:** [ADR 0005](../adr/0005-live-mode-on-linux.md), NFR-009, GAP-005, [Live mode on Linux](2026-12-17-live-mode-on-linux.md)

## Request

The owner moved from Windows to the Fedora computer and asked to carry on. The handoff
said to set the tool up there and try the live window with no board.

## Context

- A session cannot be carried between computers, so the work was picked up from the
  repository: the handoff, `TODO.md` and ADR 0005.
- Fedora 45, GNOME Shell 51.1 on Wayland, XWayland 24.1.15, Python 3.15.2.

## Decisions

- **Agent:** start `scripts/try_window.py` from the agent's side and keep its output, so
  the owner only has to use the window. Nothing is sent anywhere by that script.
- **Agent:** record only what the output shows. What left no trace in it stays open in `TODO.md`.
- **Owner:** asked for a window that shows what is happening during a manual trial.
  **Agent:** wrote `scripts/guided_trial.py`. It runs the live window as a second
  program, so that the focus moves as it would in real use, and saves every event with
  the step it belongs to.

## Discoveries

- The agent cannot install `python3-tkinter`: the project settings deny `sudo`. The owner
  installed it. It brought Tk 9.0.4.
- With Tk 9.0.4 a held key comes through as separate presses, about 30 a second, each
  let go, as ADR 0005 expected.
- Fast scrolling can arrive as up to 4 wheel steps in one event.
- A trial where the tester cannot see the output is worth little: the owner could not
  tell whether anything worked, or recall it afterwards. A saved record of each step
  also catches a Pass given to a step that was not done.
- The click that gives the live window the focus is not sent, and neither is a drag
  begun with it. A trial step must say to click first.
- Super + R reaches the window on GNOME and is sent as `win + r`.
- A tap of the Windows key alone also reaches the window, and the focus is not lost.
  ADR 0005 expected the window to hear nothing.
- The owner's LG gram sends key code 248 (the kernel's "unknown key") with no symbol
  around each tap of the Windows key. The window reported it as unsupported, which
  looked like a fault. A key with no symbol is now passed over in silence, with a test.

## Outcome

- Set up on Fedora: submodule, `.venv`, doctor OK, 452 tests pass and 4 are skipped as
  Windows only.
- The window passed for typing, a held key, Ctrl, Shift and Alt combos, click, drag,
  a drag let go
  outside the window, scroll, Shift + scroll and Super + R. Results are in `docs/findings.md`.
- A guided trial of 22 steps on 2026-12-18: 20 passed and 2 were skipped in part. The
  record showed a few things that were marked Pass but not really done, such as the
  letter after Alt+Tab. Those stay open.
- **Not done:** the items in the Testing section of `TODO.md`. Nothing with a board.
  Nothing is committed.

## Open Questions

- What does the window say while the GNOME overview is open, and is the first key
  afterwards printed?
- Qt or Tk in the long run. The trial so far gives no reason to move.
