# Frankenbrowser maintenance

Use [the release workflow](docs/upstream-upgrades.md) and the existing
`scripts/release.py` controller. Run it from the workstation. Use the
[local build guide](docs/agent-build-guide.md) for debugging.

- Follow official Brave Stable desktop releases. Check both upstream tags, the
  pinned engine, implementation tree and ordered series in `sources.lock.json`.
  A replay can change commit IDs while preserving the tree.
- Keep source adaptation on the workstation. Preserve patch authorship,
  workspace isolation, pending conflicts, build caches and failed attempts.
  Never reset a checkout to bypass a failed check.
- Keep the policy, service, container and automated browser gates. No separate
  packaged browser launch or installation belongs in the publication path.
- Keep `publish.env` and SSH keys local. Never stage the whole repository.
  Use the verified receipt and publisher for the configured Gitea RPM registry.
- Check a run's status before resuming. Do not retry ambiguous publication
  automatically. Respect the local-server approval rules for host operations.
- Only promote, publish, commit, push or register automation when authorized.
  The checked-in Orca files are inactive templates.
- Run the offline checks in the local guide when changing release tooling.
  Record promoted versions and patch changes in `docs/upgrade-history.md`.
