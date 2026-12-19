# Stable release workflow

The controller runs on the workstation with Python 3.11+, Git, curl, tar,
OpenSSH and RPM tools. Use the existing SSH key in the sibling
`infra/local-server/.local/ssh/server-investigation` and a verified host key
for `agentuser@server.local.slite.org`. See the [server setup](https://git.apps.local.slite.org/infra/local-server#frankenbrowser-builds)
and [Gitea credentials](rpm-publishing.md). A local Chromium checkout is optional.

## Start a run

```sh
python3 scripts/release.py --check
python3 scripts/release.py --promote --publish
```

`--check` resolves the official desktop release, peeled brave-core tag,
package metadata and Chromium commit. Drafts, prereleases, channel mismatches,
moved tags at the locked version and downgrades stop discovery. A matching
version returns `NO_UPDATE` without allocating a workspace. Resume an existing
unpublished build by its ID.

| Option | Effect |
| --- | --- |
| No options | Prepare, build and verify a newer Stable without promotion or upload |
| `--locked` | Reproduce the pinned version even when no update exists |
| `--rpm-release N` | Use a positive release number. Default 1 for a new version. Increment for a different build of the same version |
| `--local` | Run the same worker on the workstation in the foreground |
| `--jobs N` | Set parallel compilation jobs at creation. Default 6 |
| `--promote` | Copy verified patches and lock into the root working tree, keeping the previous inputs in the run directory |
| `--publish` | Upload and verify the exact RPM using local credentials |

## What runs where

1. The controller prints the run ID and snapshots inputs under
   `artifacts/releases/RUN_ID/baseline/`. It replays the ordered patches on
   the new Stable tag in `prepare/`. It exports the resulting series and
   candidate lock into `work/`. A locked rebuild uses the existing series.
2. The controller transfers only the files in the job manifest. The server
   verifies the scratch mount and stages a private workspace at
   `/mnt/scratch/builds/frankenbrowser/artifacts/releases/RUN_ID`. The transient unit
   `frankenbrowser-RUN_ID.service` runs as `daniel` with rootless Podman.
   One worker at a time holds the build lock on a host.
3. The worker reconstructs Brave, checks the implementation tree and runs
   Brave's dependency sync. It checks Chromium HEAD and the two files from the
   M159 fix for CVE-2026-155242. A change to either file requires [review](implementation-plan.md).
4. The worker runs plain and sanitized workspace policy tests, builds the
   component browser and runs service, container and browser suites. The
   production Release build repeats those suites with PGO and ThinLTO.
   Each attempt has its own log and test summaries. The worker checks the source
   again and records SHA-256 digests of the RPM and build configuration.
5. The workstation checks transfer hashes, inspects the RPM and generates
   `result/validation.json`. Promotion checks for intervening edits and writes
   the lock last. Publication runs after promotion when both were requested.
   Review the diff and update [release history](upgrade-history.md) before committing.

## Follow or resume

```sh
python3 scripts/release.py --status RUN_ID
python3 scripts/release.py --resume RUN_ID --promote --publish
```

Use only the ID after `--resume` plus the intended promotion and publication
flags. These two permissions are never inferred from an earlier attempt.
Build location, jobs, RPM release and sources are fixed by the original plan.

| Situation | Recovery |
| --- | --- |
| Local patch conflict | Resolve in `prepare/` using the [patch review guide](implementation-plan.md). Resume after completing the series |
| SSH disconnect | Check the unit and worker state with `--status`. Resume follows a live service without starting another |
| Failed build or reboot | Check `build.log` and the named attempt log in the build workspace. Resume starts a new transient unit when inactive. It rechecks inputs, reuses successful stages and continues incremental compilation |
| Failed transfer | Resume reuses files with verified hashes and downloads missing or corrupt results |
| Upload failed | Inspect the prior outcome. Explicit resume checks the remote identity before any upload. The saved worker result avoids rebuilding |
| Inputs changed | Keep the failed job for inspection. Start a new candidate for changed patches, lock or build helpers |

The unit survives SSH loss. It does not restart automatically on boot. A
workstation disconnect pauses collection and publishing until resume.
`state.json` records completed stages. Detailed logs and test summaries stay in
the build workspace. Keep enough scratch space for a new Chromium checkout and
both outputs per job. The controller never cleans other jobs.

## Future Orca integration

`automation/weekly-brave-upgrade.json` and its prompt are inactive templates.
No job is registered by the controller. Before enabling scheduling, decide who
authorizes retries and publication and how a promoted working tree is reviewed
and committed. The advisory precheck defers dirty or busy workspaces. A failed
job needs its run ID and an explicit recovery decision.
