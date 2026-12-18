# Session Log

One summary per working session: what was asked, the context the conversation
established, the decisions and their reasoning, what was learned, and what
shipped. Commits and the changelog record *what changed*; this log records
*why*, so a later agent or person can find it instead of rediscovering it.

**Before starting work**, read the newest rows below, then search the log for
the task's topic and read the summaries that match:

```bash
bash constitution/scripts/find_sessions.sh <keyword> [<keyword>...]
```

The scripts are bash and the commands are the same on every platform: Linux
and macOS run them as written; on Windows, run them from Git Bash or WSL.

**Before completing non-trivial work**, copy `TEMPLATE.md` to `YYYY-MM-DD-<slug>.md`, fill
it in, and rebuild the table below with
`bash constitution/scripts/build_session_index.sh .` (it is generated from the entries; do not
edit rows by hand). Summaries are append-only:
correct a mistake with a dated note, and record a change of direction in a
new summary that links the old one. A summary is not a transcript and never
carries secrets, credentials, personal data, or customer data.

`bash constitution/scripts/check_session_summaries.sh .` checks the format and
that every summary is listed here.

## Index

Newest first.

| Date | Session | Topics |
| --- | --- | --- |
| 2026-12-17 | [First trial of the live window on Fedora](2026-12-17-first-trial-on-fedora.md) | Linux, Fedora, live mode, try_window, XWayland, Wayland, GNOME, Tk 9.0.4, key repeat, mouse wheel, GAP-005 |
| 2026-12-17 | [Build the tool and adopt the constitution](2026-12-17-adopt-the-constitution.md) | constitution, submodule, CH9329, live mode, same-computer check, stuck key, demo, traceability, README |
| 2026-12-17 | [Live mode on Linux](2026-12-17-live-mode-on-linux.md) | Linux, Fedora, live mode, X11, XWayland, Wayland, Tk, tkinter, key repeat, mouse wheel, Qt, PySide6, sysfs, dialout, try_window |
