# Agent Handoff

Where things stand after the latest session. Only the newest entry is kept;
[sessions/](sessions/README.md) holds the history. Check `docs/SESSION_PLAN.md` for
interrupted work and `docs/MEMORY.md` for lasting facts before you start.

### Session: 2026-12-17

- **Accomplishments**: every command built and, except middle click and live mode, seen
  working on the real board. The engineering constitution adopted.
- **Verification Run**: all tests pass on Windows and Linux, with 99% coverage on
  Windows. All constitution checks pass in strict mode.
- **Known Blockers**: live mode needs a second computer to be tried for real.
- **Context Hints**: `AGENTS.md` first, then `docs/findings.md` and the Testing section of
  `TODO.md`.

#### Next Steps

**Human action required:** steps 2, 3 and 4.

1. [ ] **AUTOMATED** — The checks run on GitHub after the push; watch for a red run.
2. [ ] **HUMAN** — Create the first page of the GitHub wiki
   - **Why a human:** GitHub only creates a wiki through its website.
   - **Procedure:**
     1. Open the repository's Wiki tab and choose to create the first page.
     2. Save it with any text. The next push to `main` replaces it with `wiki/`.
   - **Done when:** the Wiki tab shows a page.
3. [ ] **HUMAN** — Try live mode with the board in a second computer
   - **Why a human:** it needs cables moved and someone watching the other screen.
   - **You need:** a second computer with a US keyboard layout, and the wired board.
   - **Procedure:**
     1. Plug the board's USB plug into the second computer. Keep the serial adapter in this one.
     2. Run `ch9329 --port COM5 live --log board.log`, with your own port.
     3. Work through the Testing list in `TODO.md`.
   - **Done when:** each item on that list is ticked or has a note of what went wrong.
4. [ ] **HUMAN** — Decide whether to release 0.1.0 _(blocked by step 3)_
   - **Why a human:** publishing a release is the owner's decision.
   - **Done when:** a release exists, or you have said what must come first.
5. [ ] **AGENT** — Record the results in `docs/findings.md` and the traceability table _(blocked by step 3)_
