# TODO

## Needs the hardware

- [ ] Look for a chip marking under angled light. None is visible in `docs/photos/`.
- [ ] Try `live`, including dragging, scrolling, Ctrl+click and Ctrl+Alt+Delete, with the board in a second
  computer.
- [ ] Check whether Shift + scroll, or several Shift + clicks in a row, bring up the
  Sticky Keys prompt on a Windows target. If so, keep Shift down between steps.
- [ ] See how `live` copes when the target sleeps or restarts. Any error ends it now.

## Ideas

- [ ] A button in the live window for the Windows key.
- [ ] Read USB strings (command 0x0A). Read-only, but ask the owner first.
- [ ] Other keyboard layouts, if a target needs one.
- [ ] Media keys (command 0x03).
- [ ] Offer a `pych9329` fix if the maintainer wants one
  ([issue 1](https://github.com/wevsty/pych9329/issues/1)).
