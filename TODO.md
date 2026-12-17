# TODO

## Needs the hardware

- [ ] Look for a chip marking under angled light. None is visible in `docs/photos/`.
- [ ] Try `live`, including dragging, scrolling, Ctrl+click, the buttons and
  Type clipboard, with the board in a second computer.
- [ ] Check whether Shift + scroll, or several Shift + clicks in a row, bring up the
  Sticky Keys prompt on a Windows target. If so, keep Shift down between steps.
- [ ] Run `live --log board.log` and restart the target. The window should show WAITING
  by itself and then carry on. What the board really answers then is not known, so
  put what the log shows in `docs/findings.md`.
- [ ] The same, but put the target to sleep. The window may stay LIVE until something
  is sent, so move the mouse on the pad. Note whether that wakes the target.

## Ideas

- [ ] Read USB strings (command 0x0A). Read-only, but ask the owner first.
- [ ] Other keyboard layouts, if a target needs one.
- [ ] Media keys (command 0x03).
- [ ] Offer a `pych9329` fix if the maintainer wants one
  ([issue 1](https://github.com/wevsty/pych9329/issues/1)).
