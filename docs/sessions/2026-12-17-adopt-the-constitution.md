# Session: Build the tool and adopt the constitution

- **Date:** 2026-12-17
- **Agent:** Claude Code (Claude Fable 5.2)
- **Branch / PR:** `main`, no pull request
- **Topics:** constitution, submodule, CH9329, live mode, same-computer check, stuck key, demo, traceability, README
- **Related:** [ADR 0001](../adr/0001-own-protocol-layer.md), [0002](../adr/0002-live-mode-window.md), [0003](../adr/0003-live-mode-mouse.md), [0004](../adr/0004-adopt-the-constitution.md)

## Request

Identify a USB board marked "Key & Mouse V5", then build a small tool to drive it as the
keyboard and mouse half of a KVM. Later: a live mode, with as much as possible built
before trying a second computer. Last: install the engineering constitution as a
submodule and meet its requirements as far as possible now.

## Context

- The board and the serial adapter were both on one computer, so any keystroke would
  land in the focused window. That shaped every safety rule in `AGENTS.md`.
- The owner wants small changes, plain words, and nothing personal in the public repo.

## Decisions

- **Owner:** never write config, change USB IDs or reset the board without being asked.
- **Owner:** a public repository, under the MIT license.
- **Agent:** our own protocol code, a window for live mode, and mouse positions on a pad.
  Reasons are in ADRs 0001 to 0003.
- **Agent:** pin the constitution to a release and check the import rules with our own
  test. Reasons, and what was left out, are in ADR 0004.

## Discoveries

- The board answers as a CH9329 at 9600 baud. Details are in `docs/findings.md`.
- The constitution's bootstrap script pins its newest commit, not the latest release. Its
  daily version check then warns, so the pin was moved to the release.
- The traceability checker reads any "GAP" in the tests column as a missing test. Gap
  numbers go in the status column instead.
- Its scripts need Bash, which on Windows means Git Bash.

## Outcome

- Every command works on the real board except middle click and live mode, which have not
  been tried there.
- The constitution is in place, most of its checks fail rather than warn, and the README, setup,
  command, requirement and security documents were written or split up to match.
- Left out: a release, until live mode has worked with a second computer.

## Open Questions

- How does the board answer while the other computer restarts or sleeps? `live --log` was
  built to find out.
- Nothing has been added to `docs/MEMORY.md`, because that needs the owner's approval.
