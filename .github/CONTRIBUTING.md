# Contributing

This project follows [Eric's Engineering Constitution](../constitution/CONSTITUTION.md).

## For Humans

1. Fork the repository and make a branch.
2. Set it up with [docs/SETUP.md](../docs/SETUP.md) and run `python scripts/doctor.py`.
3. Make one focused change, with its tests and docs. No hardware is needed for the tests.
4. Run `python -m pytest`, then open a pull request. Commit messages start with `feat:`,
   `fix:`, `docs:`, `test:`, `ci:` or `chore:`.

Optional: run the checks before each commit and push, with
`pip install pre-commit`, `pre-commit install` and `pre-commit install --hook-type pre-push`.

**Never paste serial numbers or full device listings** into an issue or pull request.

## For AI Agents

Read `AGENTS.md` first; its hardware safety rules are not optional. Then follow
`constitution/AI_WORKFLOW.md`. In short:

- **Session Planning**: Check `docs/SESSION_PLAN.md` for an interrupted session, then write your own plan there before implementing.
- **Project Memory**: Read `docs/MEMORY.md`. Propose additions to the user, and write them only once approved.
- **Session Log**: Search `docs/sessions/` before planning, and add this session's summary before completing non-trivial work.
- **Documentation**: Keep the demo page current and keep the drawings current in the same change.
- **Next Steps**: End every push with a Next Steps procedure, and copy it into `docs/AGENT_HANDOFF.md`.
