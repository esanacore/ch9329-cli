# Product Requirements

What the tool promises. Which tests prove it is in
[REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md). `MUST` is needed for a
release, `SHOULD` can wait. IDs are never reused.

## Product Summary

For people building their own KVM: control one computer's keyboard and mouse from another
through a CH9329 board, without leaving keys stuck or sending them to the wrong place.
The goal of the first release is that everything below has been seen working with two
computers.

## Functional Requirements

### Looking at the board

**FR-001** `MUST` report the firmware version, USB state and lock lights.

- Level: `MUST`
- Acceptance criteria:
  - `FR-001-AC-1`: `info` prints each of them, and the raw reply.

**FR-002** `MUST` show the board's config and back it up.

- Level: `MUST`
- Acceptance criteria:
  - `FR-002-AC-1`: `read-config` prints every field, and `--save` never replaces a different file.

### Acting on the target

**FR-003** `MUST` type any text a US keyboard can type.

- Level: `MUST`
- Acceptance criteria:
  - `FR-003-AC-1`: every printable ASCII character, Tab and line breaks (sent as Enter) are sent correctly, and text with any other character is refused as a whole.

**FR-004** `MUST` press key combos.

- Level: `MUST`
- Acceptance criteria:
  - `FR-004-AC-1`: a combo such as `ctrl+alt+delete` goes out as one press, and unknown names are refused.

**FR-005** `MUST` move the mouse by an offset or to a position.

- Level: `MUST`
- Acceptance criteria:
  - `FR-005-AC-1`: long moves are split and add up, and positions stay within the screen.

**FR-006** `MUST` click the left, right or middle button.

- Level: `MUST`
- Acceptance criteria:
  - `FR-006-AC-1`: the chosen button goes down and up.

### Live mode

**FR-007** `MUST` pass typing and mouse use to the other computer as it happens.

- Level: `MUST`
- Acceptance criteria:
  - `FR-007-AC-1`: keys, clicks, drags and scrolling arrive in order while the window has focus, and nothing does without it.

**FR-008** `SHOULD` offer the keys this computer keeps for itself, and type the clipboard.

- Level: `SHOULD`
- Acceptance criteria:
  - `FR-008-AC-1`: each button sends its keys, and typing the clipboard can be stopped.

**FR-009** `MUST` wait when the other computer goes away, and carry on safely.

- Level: `MUST`
- Acceptance criteria:
  - `FR-009-AC-1`: the window says WAITING, drops what is typed meanwhile, and lets go of everything before carrying on.

**FR-010** `SHOULD` record how the board behaves when asked to.

- Level: `SHOULD`
- Acceptance criteria:
  - `FR-010-AC-1`: `--log` adds one line each time a command starts to be answered differently.

## Non-Functional Requirements

### Safety

**NFR-001** `MUST` never leave a key or button down silently.

- Level: `MUST`
- Acceptance criteria:
  - `NFR-001-AC-1`: a release follows every press, also after an error or Ctrl+C, and is reported if not confirmed.

**NFR-002** `MUST` not act on the target by surprise.

- Level: `MUST`
- Acceptance criteria:
  - `NFR-002-AC-1`: outside live mode nothing acts on the target without `go` or `--yes`, and a countdown runs unless `--delay 0` is given.

**NFR-003** `MUST` never feed live mode its own keys.

- Level: `MUST`
- Acceptance criteria:
  - `NFR-003-AC-1`: `live` refuses if the board is in the same computer, and checks again before every action.

**NFR-004** `MUST` never guess at a malformed reply.

- Level: `MUST`
- Acceptance criteria:
  - `NFR-004-AC-1`: it stops and shows the raw bytes.

**NFR-005** `MUST` never change the board itself.

- Level: `MUST`
- Acceptance criteria:
  - `NFR-005-AC-1`: only the five agreed commands can be sent.

### Privacy

**NFR-006** `MUST` keep typed text out of the log.

- Level: `MUST`
- Acceptance criteria:
  - `NFR-006-AC-1`: the log holds no keys, text or positions, even if a reply echoes them.

### Maintainability

**NFR-007** `MUST` be testable without hardware.

- Level: `MUST`
- Acceptance criteria:
  - `NFR-007-AC-1`: the whole suite runs against a simulated chip on Windows and Linux.

**NFR-009** `SHOULD` run live mode on Linux as it does on Windows.

- Level: `SHOULD`
- Acceptance criteria:
  - `NFR-009-AC-1`: what X11 reports for a key, a held key, a click and the wheel becomes the same actions as on Windows, and the same-computer check works from Linux's own device list.

**NFR-008** `SHOULD` keep the protocol and key map free of input and output.

- Level: `SHOULD`
- Acceptance criteria:
  - `NFR-008-AC-1`: both import nothing that can do I/O, and modules import only what `docs/ARCHITECTURE.md` allows.

## Explicit Non-Goals

- `WON'T` write the board's config, change its USB IDs, reset it, or hide what it is.
- `WON'T` show the other computer's screen. That is the other half of a KVM.
- `WON'T` hold keys down for games.

## Release Criteria

- [ ] Every `MUST` is `Verified` in the traceability matrix.
- [ ] `live` has been used with a second computer, including a restart.
