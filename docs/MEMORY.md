# Project Memory

Lasting facts about this project, its owner's preferences, and decisions in force.
Agents read this at the start of each session.

**Nothing is added or changed here without the owner's approval.**

## User Preferences & Styling Choices

- Commit and push only when the owner says so, even if a hook or a constitution script
  tells you to. Approval for one push does not cover the next. (Approved 2026-12-17.)

## Codebase Learnings & Gotchas

None recorded yet.

## Active Project Decisions

- The `constitution/` submodule is pinned to a release, not to its newest commit. Merge a
  Dependabot update only if it lands on a release; otherwise move the submodule to the
  release by hand. See [ADR 0004](adr/0004-adopt-the-constitution.md). (Approved 2026-12-17.)
