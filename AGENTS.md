# AGENTS.md

Follows [engineering-constitution](https://github.com/esanacore/engineering-constitution).
Start with `docs/findings.md`, which separates confirmed facts from assumptions.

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

- Tests: `.venv\Scripts\python -m pytest` (no hardware needed).
- `protocol.py` and `keymap.py` stay free of I/O.
- Update tests, README, findings and CHANGELOG in the same change.
