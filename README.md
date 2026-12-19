# Frankenbrowser

Frankenbrowser is a Linux desktop fork of Brave Stable. Each workspace has its
own tabs, persistent site storage, logins, pinned tabs and [Essentials](docs/essentials.md).
The [source lock](sources.lock.json) and nine patches reproduce the fork.
The [release history](docs/upgrade-history.md) records the last published build.

## Upgrade from the workstation

Run these commands from `/home/daniel/git/frankenbrowser`. The first is a
read-only check. The second runs an eligible upgrade, updates the local patch
series and lock, and publishes to Daniel's Gitea RPM registry.

```sh
python3 scripts/release.py --check
python3 scripts/release.py --promote --publish
```

The workstation selects Stable and prepares the patches. A temporary systemd
service on `server.local.slite.org` builds and tests the component browser and
production RPM. The workstation verifies the returned files, creates a receipt
and handles Gitea. No package is installed and there is no separate browser launch.

The command prints a run ID. If the connection drops, use the same ID.

```sh
python3 scripts/release.py --status RUN_ID
python3 scripts/release.py --resume RUN_ID --promote --publish
```

Omit `--publish` to stop before upload. Omit `--promote` to leave the tracked
lock and patches untouched. No command commits or pushes this repository.
Orca scheduling is inactive.

## Where to start

| Task | Guide |
| --- | --- |
| Upgrade, check progress or recover a run | [Release workflow](docs/upstream-upgrades.md) |
| Rebuild locally or debug a test | [Local builds](docs/agent-build-guide.md) |
| Configure Gitea, verify a receipt or install Stable | [RPM distribution](docs/rpm-publishing.md) |
| Resolve an upstream conflict | [Source layout](docs/source-checkouts.md) and [patch review](docs/implementation-plan.md) |
| Check behavior after a port | [Workspace behavior](docs/implementation-status.md) |

The canonical repository is [daniel/frankenbrowser](https://git.apps.local.slite.org/daniel/frankenbrowser).
Build outputs, downloaded source trees, profiles and credentials stay outside Git.
