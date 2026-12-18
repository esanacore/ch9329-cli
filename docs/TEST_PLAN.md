# Test Plan

## Test Strategy

- **Unit tests** (`tests/`): frames, the key map, the exchange with the board, commands and
  live mode. Expected frames come from WCH's document and from replies captured from the
  real board, not from our own code.
- **Integration tests** (`tests/`): whole commands run against a simulated chip
  (`tests/fake_chip.py`), including bad replies, lost replies and Ctrl+C.
- **Tests of the documents** (`tests/test_project.py`): the demo, the import rules, the
  version and the test names in the traceability table match the code.
- **On the real board, by hand**: what worked is recorded in
  [findings.md](findings.md). These are never automated, because they type on somebody's
  computer.

The tests open no windows and no serial ports. The live window is tested against a
simulated Tk, fed the events that Windows and X11 are known to report.

## How to Run Tests

With the virtual environment active, the same on every platform:

- Full suite: `python -m pytest`
- With coverage: `python -m coverage run -m pytest`, then `python -m coverage report`
- One file: `python -m pytest tests/test_live.py`

## Coverage Targets

| Scope | Metric | Floor |
| --- | --- | --- |
| Whole package | Line + branch | 95% (checked on GitHub) |
| `protocol.py`, `keymap.py`, `device.py` | Line + branch | 100% (checked by hand) |

## Continuous Coverage Evaluation

| Date | Overall coverage | Notes |
| --- | --- | --- |
| 2026-12-17 | 99% | Baseline, on Windows. The three files above are at 100% |
| 2026-12-17 | 99% on Windows, 97% on Linux | With live mode for Linux. `linux.py` is at 100%. The Linux figure is lower because `windows.py` cannot run there |

## Coverage Gap Log

| Gap ID | Area / behavior | Risk | Related requirement | Status | TODO ref |
| --- | --- | --- | --- | --- | --- |
| GAP-001 | Live mode with a second computer, including restart and sleep | High | FR-007, FR-008, FR-009, FR-010 | Open | `TODO.md`, Testing |
| GAP-002 | Middle click on the real board | Low | FR-006 | Open | `TODO.md`, Testing |
| GAP-003 | Any command on macOS, or with a board on Linux | Medium | n/a | Open | `TODO.md`, Documentation |
| GAP-005 | The live window on a real Linux desktop: X11 and Wayland, Tk 8.6 and 9.0. A guided trial passed on Fedora 45 (Wayland, Tk 9.0.4) with no board, bar the items in `TODO.md`; X11 sessions and Tk 8.6 are untried | High | NFR-009 | Open | `TODO.md`, Testing |
| GAP-004 | `__main__.py`, two lines that start the CLI | Low | n/a | Accepted | none |

## Requirement Coverage

[REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) links every requirement to its
tests.
