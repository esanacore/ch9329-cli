# ADR 0004: Adopt the engineering constitution

Status: Accepted

Date: 2026-12-17

## Relationships

- Extends: none
- Supersedes: none
- Related: none

## Context

The project was built along the lines of Eric's Engineering Constitution, but nothing
checked that. The owner's other projects include it as a Git submodule, with checks that
run on GitHub.

## Decision

**Include it at `constitution/`, pinned to a release** (1.57.0). Pinning to its newest
commit would make the daily version check warn that we are ahead.

**Treat this as a product**, because the repository is public and others may rely on it.
So it has requirements with IDs, tests traced to them, and a demo page.

**Make the checks fail, not warn**, wherever this repository already passes. These
still only warn: the session log and its index, because automatic update pull requests
have no session, and the two checks that guess whether docs or the wiki are out of date.

**Check the import rules with our own test.** The constitution's checker works on
folders. Splitting six files into six folders only to please it would make the code
harder to read.

Left out on purpose:

| Left out | Why |
|---|---|
| Instruction files for AI tools other than Claude and Copilot | Nobody uses them here. Most tools read `AGENTS.md` |
| `docs/MVP_BACKLOG.md` | `TODO.md` already does this |
| A dimensioned drawing set | The board is a bought part, with no CAD here |
| A PDF version of the demo | It would need a PDF tool for a page this short |

## Consequences

- Cloning needs `--recurse-submodules`. The tool itself works without it.
- Dependabot opens a pull request whenever the constitution's main branch moves. Merge one
  only if it lands on a release. Otherwise move the submodule to the release by hand.
- There are more documents to keep current. Tests cover the demo, the import rules and
  the test names in the traceability table, but not whether the prose is true.

## Alternatives Considered

- **Only link to it**, as before: nothing is enforced, and the rules can change unnoticed.
- **Copy the rules in**: copies drift apart.
