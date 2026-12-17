# Operations

Nothing is deployed or hosted. This is a tool someone runs on their own computer.

## Deployment

Releasing a version:

1. Set the new number in `VERSION`. The package reads it from there.
2. Give `CHANGELOG.md` a dated section, and update the version in `README.md`,
   `wiki/Home.md` and `docs/drawings/plate.svg`.
3. Run the tests, commit, and push.
4. Tag that commit `vX.Y.Z`, push the tag, and publish a GitHub release.

The owner approves every push and release. To undo one, publish a fixed version.

## Monitoring & Observability

- Problems are printed, with the raw bytes of any strange reply.
- `live --log FILE` notes when the board starts to answer differently.
- Checks on GitHub run for every pull request and every push to `main`. Five of them also run daily.

## Backup and Restore

`docs/config-backup.bin` is the board's factory config. The tool cannot write config, so
there is nothing to restore with it. It is there to compare against. Shorting the
board's reset pads for over 3 seconds restores factory settings.

## Incident Response

- **A key or button is stuck down:** unplug the board's USB plug.
- **Something private was pushed:** treat it as public from that moment, replace it if it
  is a credential, and only then remove it.
- **A security problem:** see `.github/SECURITY.md`.
