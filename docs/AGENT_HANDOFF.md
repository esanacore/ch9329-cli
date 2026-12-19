# Agent Handoff

Where things stand after the latest session. Only the newest entry is kept;
[sessions/](sessions/README.md) holds the history. Check `docs/SESSION_PLAN.md` for
interrupted work and `docs/MEMORY.md` for lasting facts before you start.

### Session: 2026-12-17 to 2026-12-19

- **Accomplishments**: every command built and, except middle click and live mode, seen
  working on the real board from Windows. The engineering constitution adopted. Live mode
  is now written for Linux too, in an X11 window. The tool is set up on Fedora 45, and
  the window passed a first trial there with no board (`docs/findings.md`).
- **Verification Run**: on Fedora 453 tests pass and 4 are skipped as Windows only. The
  checks on GitHub passed for `367f5d7`. The tests last ran on Windows before that
  commit, which changed only the Linux side of `live.py` and the trial scripts.
- **Known Blockers**: live mode needs a second computer to be tried for real. On Linux
  a guided trial passed bar a few items, which are in the Testing section of `TODO.md`.
- **Where to pick up**: step 3 below. Everything is pushed. The full record of the
  guided trial is only on the Fedora computer, in `private/trials/`.
- **Context Hints**: `AGENTS.md` first, then `docs/findings.md`, the Testing section of
  `TODO.md`, and [ADR 0005](adr/0005-live-mode-on-linux.md) for Linux.

#### Next Steps

**Human action required:** steps 2, 3, 4 and 5. Step 2 is done.

1. [x] **AUTOMATED** — The checks run on GitHub after the push; watch for a red run.
2. [x] **HUMAN** — Set the tool up on Fedora
   - **Why a human:** it is your other computer.
   - **Procedure:**
     1. `git clone --recurse-submodules https://github.com/esanacore/ch9329-cli.git`
     2. `sudo dnf install python3-tkinter`
     3. In the folder: `python3 -m venv .venv`, `source .venv/bin/activate`,
        `pip install -e ".[dev]"`, then `python scripts/doctor.py` and `python -m pytest`.
   - **Done when:** the doctor prints OK and the tests pass.
3. [ ] **HUMAN** — Try the live window on Fedora with no board
   - **Why a human:** it needs someone at the keyboard and mouse, watching the output.
   - **Procedure:**
     1. Run `python scripts/guided_trial.py --from named`. Nothing is sent anywhere.
     2. Do the steps named in the Linux part of the Testing list in `TODO.md`, and
        skip the rest. They passed on 2026-12-18.
   - **Done when:** each item is ticked or has a note of what the window printed instead.
4. [ ] **HUMAN** — Try live mode with the board in a second computer _(blocked by step 3 on Linux)_
   - **Why a human:** it needs cables moved and someone watching the other screen.
   - **You need:** a second computer with a US keyboard layout, and the wired board. On
     Linux, membership of the `dialout` group (`docs/SETUP.md`).
   - **Procedure:**
     1. Plug the board's USB plug into the second computer. Keep the serial adapter in this one.
     2. Run `ch9329 --port /dev/ttyUSB0 live --log board.log`, with your own port.
     3. Work through the rest of the Testing list in `TODO.md`.
   - **Done when:** each item on that list is ticked or has a note of what went wrong.
5. [ ] **HUMAN** — Decide whether to release 0.1.0, and whether to move to Qt _(blocked by step 4)_
   - **Why a human:** both are the owner's decisions.
   - **Done when:** a release exists, or you have said what must come first.
6. [ ] **AGENT** — Record the results in `docs/findings.md`, ADR 0005 and the traceability table _(blocked by steps 3 and 4)_
