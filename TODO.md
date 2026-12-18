# TODO

The living roadmap. Finished items are removed; the changelog records them.

## Testing

On Linux, before any board is connected (GAP-005). Most of the trial passed on Fedora 45;
see "The live window on Fedora" in `docs/findings.md`. Run
`python scripts/guided_trial.py --from named` for what is left:

- [ ] F1 to F12, the arrows, Insert, Home, End, Page Up and Page Down (step `named`).
- [ ] Open the GNOME overview and come back, and Alt+Tab away and back. Check that the
  first key afterwards is sent once (steps `overview` and `switch`).
- [ ] Shift + click (step `mouse-modifiers`), and Stop typing part way (step `clipboard`).
- [ ] Look into the odd colours while the live window is resized. They settle when the
  pointer moves.

These need the board.

- [ ] Try `live`, including dragging, scrolling, Ctrl+click, the buttons and
  Type clipboard, with the board in a second computer (GAP-001).
- [ ] Check whether Shift + scroll, or several Shift + clicks in a row, bring up the
  Sticky Keys prompt on a Windows target. If so, keep Shift down between steps.
- [ ] Run `live --log board.log` and restart the target. The window should show WAITING
  by itself and then carry on. What the board really answers then is not known, so
  put what the log shows in `docs/findings.md` (GAP-001).
- [ ] The same, but put the target to sleep. The window may stay LIVE until something
  is sent, so move the mouse on the pad. Note whether that wakes the target.
- [ ] Try `mouse-click middle` on the board (GAP-002).
- [ ] Look for a chip marking under angled light. None is visible in `docs/photos/`.

## Features

- [ ] Read USB strings (command 0x0A). Read-only, but ask the owner first.
- [ ] Other keyboard layouts, if a target needs one.
- [ ] Media keys (command 0x03).
- [ ] Decide whether the buttons in the live window should name the keys they send, such
  as Ctrl+Shift+Esc for Task Manager. Their labels suit a Windows target only.

## Technical Debt

- [ ] Release 0.1.0 once `live` has worked with a second computer.

## Refactoring

Nothing known.

## Documentation

- [ ] Try the Linux steps with a real board, and the macOS steps at all.
- [ ] After the first trial on Fedora, decide whether to move the live window to Qt
  ([ADR 0005](docs/adr/0005-live-mode-on-linux.md)).

## Nice-to-Have

- [ ] Run `ruff` in the checks on GitHub.
- [ ] Offer a `pych9329` fix if the maintainer wants one
  ([issue 1](https://github.com/wevsty/pych9329/issues/1)).
