# OTS Software Inventory

Every piece of third-party software this project depends on. Update it in the same
change that adds, removes or upgrades one. IDs are never reused.

## Managed Dependencies

Declared in `pyproject.toml`. Names match it exactly, because
`constitution/scripts/check_ots_inventory.sh` compares them.

| Component ID | Name | Version | Supplier / Maintainer | Purpose | License | Risk | Verification | Anomaly Review | Update Policy | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OTS-001 | `pyserial` | `>=3.5,<4` | pyserial project | Open, read and write the serial port | BSD-3-Clause | Low | Used on the real board; every reply is checked in our own code. No release since 2020 (ADR 0001) | https://github.com/pyserial/pyserial/issues — not reviewed yet | range, Dependabot | Active |
| OTS-002 | `pytest` | `>=8` | pytest-dev | Run the tests (development only) | MIT | Low | Development tool, not shipped | https://github.com/pytest-dev/pytest/issues — not reviewed yet | range, Dependabot | Active |
| OTS-003 | `coverage` | `>=7.4` | Ned Batchelder and contributors | Measure test coverage (development only) | Apache-2.0 | Low | Development tool, not shipped | https://github.com/nedbat/coveragepy/issues — not reviewed yet | range, Dependabot | Active |
| OTS-004 | `setuptools` | `>=84.1` | Python Packaging Authority | Build the package (build only) | MIT | Low | Build tool, not shipped. Older versions have known security problems | https://github.com/pypa/setuptools/issues — not reviewed yet | range, Dependabot | Active |

## System-Level OTS

| Component ID | Name | Version | Supplier / Maintainer | Purpose | License | Risk | Verification | Anomaly Review | Update Policy | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OTS-101 | Python, with Tk | 3.10 or newer | Python Software Foundation | Runtime, and the live window | PSF-2.0, TCL | Low | Tests run on the oldest and the current version. Linux packages Tk separately, as 8.6 or 9.0; live mode allows for both but has not run there | https://github.com/python/cpython/issues — not reviewed yet | `.python-version`, by hand | Active |
| OTS-102 | CH9329 firmware | V1.4 | WCH | The chip on the board | Proprietary | Medium | Every command tried on the real board except middle click and live mode; see `docs/findings.md` | No public tracker known | Cannot be updated by this tool | Active |
| OTS-103 | GitHub Actions `checkout`, `setup-python` | Pinned by commit in `.github/workflows/` | GitHub | Run the checks | MIT | Low | Pinned by full commit, read-only token except to publish the wiki | https://github.com/actions/checkout/issues — not reviewed yet | Dependabot | Active |
| OTS-104 | Eric's Engineering Constitution | `constitution/VERSION` | esanacore | Shared rules and the scripts that check them | See `constitution/LICENSE` | Low | Pinned as a Git submodule | https://github.com/esanacore/engineering-constitution/issues — not reviewed yet | Dependabot | Active |

## Review Cadence

Look through the Anomaly Review links before each release, and replace the note with
the date.
