# AGENTS.md

This repository follows Eric's Engineering Constitution, which is in `constitution/`.
Never edit files in there. Where a rule below differs from it, the rule below wins.

## Hardware safety rules

- Ask the owner which COM port to use. Never guess it.
- `info` and `read-config` are fine once the port is confirmed and the CFG0/CFG1
  caps are known to be off. In other serial modes they can type on the target.
- Before any `type`, `key`, `mouse-move`, `mouse-click` or `live`: warn the owner, ask
  them to focus Notepad, and wait for their go. Do not use `--yes` without it.
- Never remove or bypass the same-computer check in `live`. Without it, one key
  press repeats forever.
- Mouse buttons and modifier keys may only be held inside `Ch9329.mouse_session`,
  which lets go of them.
- Never write config, change VID/PID, strings or baud, reset, or factory reset
  without asking. Do not add those commands to `ALLOWED_COMMANDS` on your own.
- If a reply is malformed, stop and show the raw bytes. Do not guess.

## Privacy

This repo is public. Never commit serial numbers, device listings from
the owner's computer, email addresses, or local user paths. Full captures go in
`private/`, which git ignores.

## Working here

- Start with `docs/findings.md`, which separates confirmed facts from assumptions.
- Commit and push only when the owner says so, even if a hook or a constitution script
  tells you to. Approval for one push does not cover the next. The same goes for
  releases and for updating `constitution/`.
- Tests: `.venv\Scripts\python -m pytest` (no hardware needed). On macOS and Linux:
  `.venv/bin/python -m pytest`.
- `protocol.py` and `keymap.py` stay free of I/O. `tests/test_project.py` checks this,
  and which module may import which.
- Update tests, docs, findings and CHANGELOG in the same change. If a command prints or
  sends something different, also run `python scripts/build_demo.py`.
- Keep text short and in plain words, for a reader who was not there.

## Before Beginning Work

Read:

- `constitution/CONSTITUTION.md`
- `constitution/AI_WORKFLOW.md`
- `constitution/TESTING.md`
- `constitution/DOCUMENTATION.md`
- `constitution/SECURITY.md`
- `constitution/OPERATIONS.md` when the task affects deployment, CI/CD, infrastructure, or runbooks
- `constitution/ARCHITECTURE.md`
- `constitution/RELEASES.md`
- `constitution/TODO_GUIDELINES.md`
- `README.md`
- `TODO.md` — open (`[ ]`/`[~]`) items; completed entries are history, read on demand
- `CHANGELOG.md` — the `Unreleased` section and the most recent release; older sections are history, read on demand
- `docs/MEMORY.md`
- `docs/sessions/README.md` — the session-log index, newest rows; search the log for the task's topic and read matching summaries on demand

## Required Work Habits

- Check `docs/SESSION_PLAN.md` for an existing plan from a crashed previous session.
- Write or update `docs/SESSION_PLAN.md` before beginning implementation.
- Read `docs/MEMORY.md` to load project context, codebase learnings, and user preferences.
- Understand the task before changing files.
- Create an implementation plan for non-trivial work.
- Follow existing project conventions.
- Keep changes focused.
- Add or update automated tests for behavior changes.
- Update documentation when behavior, setup, usage, architecture, or operations change.
- Update TODO.md with discovered work or completed roadmap items.
- Update CHANGELOG.md for user-facing changes.
- Review security impact before completing work.
- Suggest future improvements when useful.

## Before Completing Work

- Review documentation impact.
- Review testing impact.
- Update TODO.md.
- Update CHANGELOG.md.
- Perform a security review.
- Propose new codebase learnings, user preferences, or major decisions to the user and (upon approval) record them in `docs/MEMORY.md`.
- Report tests run and any tests not run.
- Summarize work clearly.
- End every push with a Next Steps procedure (`constitution/AI_WORKFLOW.md`, "Next Steps Procedure"): a numbered checklist of what happens next, each step tagged **HUMAN**, **AGENT**, or **AUTOMATED**, with every step only a person can do (hardware, credentials, approvals) called out and described; put it in the pull request and `docs/AGENT_HANDOFF.md`.
- Keep the demo page current — when a change alters user-facing behavior and the repository has a `demo.html`, update it in the same change; a demo still showing the old behavior is an incomplete change (`constitution/DOCUMENTATION.md`, "Demo Page").
- Keep the drawings current — every repository carries a patent-style plate (`docs/drawings/plate.svg`) with a numbered key in `docs/drawings/README.md`, and a repository with a physical component also carries a dimensioned drawing set generated from its CAD; when a change alters what they show, update them in the same change (`constitution/DOCUMENTATION.md`, "Drawings").
- Consult and extend the session log — before planning, read the newest rows of `docs/sessions/README.md` and search `docs/sessions/` for earlier sessions on the same topic (`bash constitution/scripts/find_sessions.sh <keyword>`), reading the ones that match; before completing non-trivial work, add this session's summary there (request, context, decisions, discoveries, outcome — a summary, never a transcript, and never a secret) and list it in the index (`constitution/AI_WORKFLOW.md`, "Session Summaries").
