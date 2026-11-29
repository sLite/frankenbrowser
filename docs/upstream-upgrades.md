# Regular upstream Brave upgrades

Frankenbrowser follows Brave's nightly line through official nightly release
tags while retaining its workspace and container behavior. The weekly job
discovers an eligible release, replays our changes onto that release,
synchronizes its matching Chromium dependencies, validates a complete browser,
and promotes a verified local build. A failed candidate leaves the working
browser available.

The scheduled run is Wednesday at 14:00 in `Europe/Vienna`, including daylight
saving changes, once the job is registered in Orca (see the end of this runbook).
Orca runs a fresh agent session, with the provider set in the automation config,
in the main checkout. The missed-run grace is three hours, so an afternoon run can
catch up until 17:00. The local Orca scheduler, machine and configured provider
must be available.
This weekly cadence is not an emergency security-update service; run the same
process manually for urgent upstream fixes.

## Maintainer preferences

These choices by the maintainer apply to every run, manual or scheduled, and
take precedence over the generic stable-release and maintenance-checkout steps
below:

- **Release line:** upgrade to the newest official *Nightly* release published
  in `brave/brave-browser` (release name starting with `Nightly`, not a draft),
  pinned to its brave-core tag commit. Do not use a floating brave-core `master`,
  and do not move to the stable or beta lines. GitHub's prerelease flag is
  inconsistent for nightly releases, so select by name and numeric version.
- **Workspace:** upgrade in place in the main checkout. Before rebasing, record
  the baseline and lease under `artifacts/upgrades/<run-id>/`, tag the current
  `frankenbrowser` commit as `frankenbrowser-pre-<version>`, and work on a
  candidate branch `upgrades/brave-<version>-<run-id>`. Do not create a separate
  maintenance checkout; where later steps mention one, use the main checkout and
  the candidate branch. The installed RPM remains the working browser while the
  development build output is rebuilt.

## Repository and build boundaries

| Location | Role |
| --- | --- |
| Project root | Runbook, build helpers, patches, source lock and upgrade history |
| `brave/src/brave` | Independent Brave Git repository; `origin` is official brave-core |
| `brave/src` | Independent Chromium Git repository and matching DEPS checkouts |
| `zen` | Reference source; not updated by this job |
| `sources.lock.json` | Exact active upstream base, implementation and engine revisions |
| `patches` | Portable implementation changes, in the order specified by the lock |
| `artifacts/upgrades/<run-id>` | Release evidence, logs, reports and run state |
| Separate maintenance workspace | Candidate source trees and reusable build output |

`brave/`, `zen/`, profiles and artifacts are ignored by the root Git repository.
A new root worktree therefore has no browser sources. Never assume a root Git
checkout or patch export alone is a complete browser source bundle.

Use a persistent maintenance workspace for actual upgrades. Its Brave, Chromium,
DEPS, JS dependencies and output directories must be independent of the working
checkout. Immutable Git objects and supported download caches may be reused;
writable source trees, generated headers, node_modules and build outputs may not
be shared. Never symlink the maintenance source tree to the active source tree.

The current build helper uses the fixed container name `frankenbrowser-build`.
Serialize browser builds on one machine unless that helper is deliberately
extended and tested for separate build roots and resource limits.

## Release and authorization policy

- Select the newest official published Nightly desktop release from
  `brave/brave-browser` (see Maintainer preferences). Reject drafts, stable and
  beta channels, and unrelated Git tags. Cross-check the selected version
  against its official brave-core source ref.
- Compare numeric Brave version components and the pinned Chromium version with
  the active lock. Do not use lexical sorting or release dates alone.
- Never downgrade. Do not switch to the stable or beta lines to find an update.
- A release with the same version and different source SHA needs an explicit
  explanation from upstream; do not automatically replace a recorded tag.
- Fetching, local candidate branches, compatibility fixes, local commits and
  promotion after the gates below are part of the authorized recurring job.
  Publication of a validated Frankenbrowser RPM to the Gitea registry configured
  in the main checkout's ignored `publish.env` is also authorized. Git pushes, PR
  creation, publication elsewhere and host-wide installation are outside scope.
- Follow the repository instructions. In particular, never delete caches or
  build output to repair a failed upgrade. Preserve failed candidates and logs.

## 1 Check availability and capture the baseline

Start in the canonical project root (for the scheduled job, the workspace path in
`automation/weekly-brave-upgrade.json`) and read this runbook, the active source
lock, applicable AGENTS.md files and the current automation prompt. Run:

```sh
python3 scripts/upgrade-precheck.py
```

This checks for local changes, unfinished Git operations, the named build
container, source/build/test processes and the initial validation continuation.
The scheduled precheck is advisory: Orca's Run now bypasses it, and it cannot
prevent another process starting later. Repeat the checks before source changes
and promotion. Inspect Orca's active agents and previous automation runs too.

If another build, sync or editing agent owns either checkout, return `DEFERRED`.
Do not stop it, stash its work, reset its files or treat its outputs as a completed
baseline. An unfinished initial prototype build is also a deferred baseline.

Record a run ID using a UTC timestamp and a unique suffix. Keep a run-scoped
lease record at `artifacts/upgrades/active-run.json` with the run ID, Orca run or
session identity, start time and maintenance path. Create it exclusively; a
second owner must not overwrite it. On finding an older lease, inspect the Orca
run and job liveness. Resume it or archive it only after proving the previous
owner has ended. Unknown ownership means defer. Release only your own lease.

Record both repositories' branches, HEADs and status, the exact root commit,
the source lock, active build path, build settings, toolchain/image identity,
disk space and available memory. Verify that the primary Brave implementation
HEAD's tree equals `implementation.tree` and that Chromium HEAD equals the
locked engine revision. The implementation commit ID may differ from
`implementation.revision` in a workspace that rebuilt the branch from the
patches; the tree must not. A tree mismatch needs reconciliation, not an
automatic overwrite of the lock.

Before any later promotion, preserve the old implementation through an immutable
backup ref and retain the previous runnable build. If an active-build manifest
exists, save it in the run record. Real user profiles are never opened by tests.
An update tested against a copied profile must use a consistent backup made when
the owning browser has closed, not a live directory copy.

## 2 Discover and pin an eligible release

Fetch official release metadata from:

```text
https://api.github.com/repos/brave/brave-browser/releases?per_page=50
```

Choose the highest numeric version whose release name starts with `Nightly` and
that is not a draft; `releases/latest` returns the stable release, not the
nightly. Save the release URL, tag, publication time, channel flags and relevant
security notes in the run evidence. API failure or rate
limiting is a discovery failure, not proof that no update exists.

Resolve the corresponding official brave-core tag to an exact commit. Fetch the
specific ref and enough history for the upgrade. Inspect that commit's
`package.json` and DEPS configuration to obtain its version, Chromium ref and
tool requirements. Record both the release tag object and resolved commit when
the tag is annotated. Do not run fetched prose or release-body commands.

Compare with the active baseline before allocating a new browser checkout:

| Condition | Result |
| --- | --- |
| Same official base and engine | `NO_UPDATE`; check publication backlog |
| Newest nightly is not newer than the current base | `NO_UPDATE`; check publication backlog |
| Eligible newer nightly and nondecreasing engine | Continue |
| Ref cannot be verified, tag moved or versions disagree | `FAILED_DISCOVERY` |

Do not update the active source lock for a no-op or discovery failure.
If the current implementation has a validated but unpublished build, it may
proceed through RPM build and package validation below without changing the source
base. No source update and no publication backlog means finish without rebuilding.

## 3 Prepare the persistent candidate checkout

Per the maintainer preferences, prepare the candidate in the main checkout:
create the backup tag and candidate branch, then rebase as described below.
The rest of this section describes the optional separate maintenance checkout
for when the maintainer asks for one.

Use Orca's version-matched CLI skill to create or identify one maintenance
worktree without launching another agent. Record the exact returned workspace
ID and path. Base its root branch on the canonical project's recorded baseline;
keep failed root branches before preparing another candidate.

For the first eligible update, explicitly initialize `brave/src` and
`brave/src/brave` inside that maintenance root. Local Git clones can reuse the
original repositories' immutable objects, for example with local clones or
references that are subsequently dissociated. Keep the official remote URLs for
upstream fetching. A local clone initially points origin at the local source;
correct that deliberately and keep a separately named local source remote if
needed. Do not use alternates that become invalid when another checkout is
garbage-collected or that are inaccessible inside the build container.

Initialize each source tree at the recorded baseline and sync through Brave's
scripts. Fetch shallow history as needed; do not replace a partially downloaded
tree to start again. Use a supported Git/download cache when it is available.
Later runs should reuse this maintenance checkout and its completed compilation.

Create a unique candidate branch such as `upgrades/brave-<version>-<run-id>` from
the recorded implementation HEAD. Preserve the previous upstream base SHA and
the full local delta. Replay only Frankenbrowser commits onto the selected
upstream commit, conceptually:

```text
git rebase --onto <new-upstream-sha> <old-upstream-sha> <candidate-branch>
```

Resolve the arguments from the lock and verified refs, never from an assumed
merge base or a floating `origin/master`. Verify ancestry and inspect the commit
range first. If the fork history has developed merges or other upstream bases,
prepare a deliberate replay plan rather than flattening or dropping commits.

Brave converts more of its `#define` overrides of Chromium into plaster rules
(`rewrite/**/*.yaml`) over time; when a conflict shows an override moved, port
our change into the corresponding rule rather than reviving the define. Generated
`patches/*.patch` files that conflict can temporarily take upstream's text; after
the engine sync, run `tools/cr/plaster.py apply --all` (with `vendor/depot_tools`
on `PATH`), check that `plaster.py check` passes and fold each regenerated file
into the patch that owns its rule.

Resolve routine conflicts in the candidate and use range-diff plus the final
upstream-to-candidate diff to review the adaptation. A change incorporated by
upstream can be removed from our patch stack only after equivalent behavior is
shown by tests. Keep core behavior in Frankenbrowser components and minimize
direct changes to Brave and Chromium.

Particularly inspect storage partition APIs, tab creation/restore, hidden-tab
selection and layout, tab search, beforeunload handling, preference registration,
container orphan cleanup, generated strings and GN target boundaries. Regenerate
Plaster-generated patches from their rewrite definitions when necessary.

If adaptation cannot be completed, preserve the candidate branch, conflict state
and evidence and report the precise blocker. Never resolve an upstream conflict
by removing workspace isolation or reducing the acceptance criteria.

## 4 Sync the matching engine and build

From the candidate's Brave source, install locked dependencies and run the
version's normal `pnpm run sync` flow with the Node and pnpm versions its
`package.json` `devEngines` require (Node 26 and pnpm 11.28.11 or newer for
1.102.48). Run them through `npm exec --package=node@<major> --package=pnpm@<major>`
when the host versions differ, and update `build/linux/Containerfile` to match. Confirm that the checked-out candidate
branch/HEAD survives it. Sync the exact Chromium ref specified by that candidate
and record the resolved engine SHA. Let Brave apply its own and our Chromium
patches, sync DEPS and run toolchain hooks.

Use the checked-out scripts' actual options. Avoid blanket `--force`, `--init`,
dependency deletion, reset or clean operations as generic recovery steps.
Unexpected modifications in a derived engine checkout must be preserved and
explained before a sync can overwrite them. Do not override a newer Brave
revision's expected engine to reuse the old build.

When Node/pnpm run inside an Orca session or another AppImage wrapper, clear
`APPIMAGE` and `APPDIR` when invoking them; the
Ubuntu build container does not need the host wrapper environment. Validate the
candidate's Node/pnpm requirements, release build timestamp and toolchain hooks.

Run the helpers from the maintenance root, so their inferred source root and
output are the candidate's own tree:

```sh
python3 scripts/test-workspaces.py
python3 scripts/test-workspaces.py --compiler clang++ --sanitize
python3 build/linux/build-browser.py --jobs 6 --verify
```

Reuse or deliberately rebuild the supported container image as required by the
new version. Start with six local compilation jobs and adjust to measured memory
availability; never infer safe parallelism from total CPU count or swap alone.
If build helpers need adaptation, make and test that change on the candidate root
branch. Optional features disabled in the component configuration must remain
recorded; never describe it as a full-featured release build.

Wait for linking and every test process to finish. Keep separate complete logs
and JSON summaries associated with the exact candidate SHA and GN arguments.
After any code change, rebuild and rerun the affected gates. Compiler success,
an older test report or a background build starting is not upgrade validation.

## 5 Run the acceptance gates

All required gates must pass before promotion. A missing or skipped required
test is a gap to resolve, not a green result.

| Area | Required behavior |
| --- | --- |
| Build and dependency graph | Browser and focused binaries link; custom GN/header checks and patches pass |
| Workspace lifecycle | Create, rename, switch and delete preserve stable identity rules |
| Automatic identity | New tabs, links, new windows and popups use their correct workspace without manual assignment |
| Login separation | Work and Home at the same origin have independent cookies and site storage |
| Native tab projection | Only the active workspace appears; inactive pins/groups cannot leak through layout, traversal or MRU |
| Search and commands | Open-tab/omnibox/semantic results, selection ranges, bulk close and duplicate close respect the workspace |
| Background actions | A hidden opener retains identity without switching focus or exposing its tabs |
| Restart | Registry, active workspace and both persistent login identities survive process restart |
| Essentials | Workspace-local tiles reuse their native page, keep their container, survive close/discard/restore and retain saved edits/order; dormant tiles stay unloaded |
| Deletion | Close owned tabs/popups before erasure; honor beforeunload cancellation; clear storage and reject old identities |
| Recovery | Interrupted or failed cleanup is retried without destroying another workspace's storage |
| Restore and UI smoke | Reopen/session restore, horizontal and supported vertical tabs, dialogs and native workspace controls work |

The focused suite currently covers policy/service behavior and many browser
scenarios, including PRE_/restart pairs for workspaces and Essentials. Inspect its actual coverage at the new
revision and add meaningful tests for uncovered regressions found during the
upgrade. Optional semantic-search checks may be omitted only in configurations
where that product feature is compiled out; record that scope explicitly.

Use fresh temporary profiles and local test servers. Keep the browser sandbox
enabled. Run native UI smoke checks, including the final staged executable,
rather than inferring rendering from object compilation. If an existing known
prototype limitation prevents a required gate, report `FAILED_VALIDATION` with
the limitation; do not silently grandfather it into the updated browser.

## 6 Prepare a reproducible and runnable candidate

Export the rebased implementation commits relative to the new upstream base
into `patches/`, replacing the previous series. The source lock must explicitly
list only that active ordered series; do not keep old and new patch sets side by
side. Keep historical patches through version control and retained release records.

Verify reproduction in a temporary Git index: read the exact upstream tree,
apply the exported series with `git apply --cached`, write the resulting tree,
and compare its tree ID with the tested implementation. This verifies the whole
delta without touching a live source checkout. Record the check and patch hashes,
and record the tested tree as `implementation.tree` in the lock.

Prepare updated root metadata containing the upstream and implementation SHAs,
the implementation tree ID,
Brave/Chromium versions and engine SHA, active patches, build settings, test
summaries, candidate path and previous baseline. Update the upgrade history with
compatibility fixes and any user-visible changes. Commit only task-owned files.

Before local promotion, stage a complete runnable build under an immutable,
versioned release directory in the canonical project. Use the pinned packaging
flow when it supports the build configuration, or collect its complete GN runtime
dependency set. A component browser executable by itself is not a runnable bundle:
include the required shared libraries, resources, locales, data and helper files,
preserving executable permissions and verified symlinks. Do not copy the entire
object/cache tree as a substitute for identifying runtime files.

The current launcher directly uses `brave/src/out/frankenbrowser/frankenbrowser`; it does
not yet support versioned installed builds. Before the first automatic promotion,
extend it and the staging tooling to select an active-build manifest with an
explicit executable path and source provenance. Preserve the existing development
launch behavior when no manifest is selected. Test path validation, an absent or
incomplete bundle, the separate development profile and the fallback behavior.
This small local adaptation is part of the first upgrade; do not pretend the
current launcher already has an unsupported option.

Smoke-test the staged bundle using a disposable profile after the final copy,
with the maintenance output unavailable to dependency resolution. The bundle
must remain runnable when the maintenance checkout is rebuilt next week. Keep
the old selected bundle untouched. Build a separately validated optimized bundle
if distributing a release configuration; component tests do not validate a
different release binary automatically.

## 7 Promote the verified local version

Recheck the canonical root and Brave HEADs, cleanliness, active jobs and lease
against the captured baseline. If they changed, keep the verified candidate but
return `DEFERRED_PROMOTION`; never overwrite intervening development.

Fetch the exact tested implementation objects from the maintenance repository
into a local candidate ref in the primary Brave repository. Preserve the old
`frankenbrowser` ref with an immutable backup tag. Check that no other worktree
has the branch checked out. With the primary checkout clean and idle, switch to
the verified commit detached, update the local `frankenbrowser` ref with an
expected-old-SHA compare-and-swap, then switch back to that branch. This is a
local, backed-up ref update after a rebase, not a force push. Never use a hard
reset or discard dirty files to make it succeed.

Synchronize the primary engine/DEPS to the newly recorded versions without
building into or overwriting the old runnable output. The tested bundle remains
independent of this source sync. Verify the actual primary source HEADs (the
implementation by tree ID) against the proposed lock before committing the
active metadata.

Promote the prepared root metadata through a normal fast-forward or reviewed
commit based on the still-current root baseline. Confirm that exported patches,
lock and primary source tree describe the tested candidate. Select the verified
bundle by atomically replacing the active-build manifest on the same filesystem.
Save the old manifest and root/source refs in the run record before replacement.

These are multiple repository/filesystem operations, not one atomic transaction.
Use a staged promotion journal recording each completed boundary. If a boundary
fails, preserve the old active-build pointer, report the partial source state and
restore only this run's changes when ownership and expected SHAs are verified.
Never leave a lock claiming an uncompleted upgrade succeeded. The original
`repositories[].revision` entry for brave-core must be updated to the new upstream
base, not to the Frankenbrowser implementation SHA.

Tag the verified implementation and record a successful upgrade only after a
launch through the canonical launcher resolves to the staged build and passes a
final smoke check. Do not switch an already-running user's browser to a new
binary, migrate a real profile in the background, or replace system Brave.

## 8 Build and publish the verified RPM

Follow [RPM publishing](rpm-publishing.md). Use `build/linux/build-rpm.py` in the
maintenance checkout to build and test the default production Release configuration
with browser/V8 PGO and ThinLTO in its own output directory. Preserve its
`build-configuration.json` and profile hashes with the validation evidence.
Install and smoke-test the exact RPM in a disposable environment with a fresh profile and the browser sandbox enabled. A green
component build alone is insufficient.

Create the validation receipt from the exact RPM and selected source lock, and
mark checks passed only after their recorded processes complete. Publish with
`scripts/publish-rpm.py`, passing
`--credentials <canonical-project-root>/publish.env` and an explicit
`--validation-report` and `--record` under this run's artifacts. Never copy the
credentials file into the maintenance worktree or a container. Use the configured
owner's RPM registry, not Git release attachments or an unrelated destination.

Wait for remote content verification and save the receipt. A conflicting package
identity requires a new RPM Release, not deletion or replacement of the existing
package. Preserve a locally promoted build if publication fails, report
`FAILED_PUBLICATION` separately, and leave evidence for an explicit retry. Record
`PUBLISHED` or `ALREADY_PUBLISHED` as publication outcomes only after verification.

## Failure handling and rollback

Preserve candidate refs, source modifications owned by the failed adaptation,
logs, downloaded dependencies and outputs. Abort a rebase only when it is this
run's own rebase and its useful conflict work has been saved. Do not clean up a
failed directory merely to get a green-looking tree.

Before promotion, rollback means leaving the selected working build and lock
unchanged. After promotion, selecting the prior immutable build manifest restores
the prior executable. Source rollback uses the recorded root/core refs and exact
old engine synchronization, with the same cleanliness and ownership checks.
An older executable may not accept a profile migrated by a newer one; restore a
consistent pre-update profile backup into a separate directory when needed.
Never downgrade a live profile in place or erase the newer profile.

No automatic retries of ambiguous promotion steps. Read the promotion journal,
refs, manifest and run history to establish which steps actually completed.
Disk shortage or a cache-related failure is reported without deleting build
outputs. Keep the automation schedule unchanged during a run.

## Run reports and automation management

Write `artifacts/upgrades/<run-id>/report.md` and `result.json` in the canonical
project for every launched run, including no-ops and deferrals. The result records
the outcome, timestamps, release evidence, old/new versions and SHAs, candidate
and bundle paths, checks performed, failures, promotion journal and rollback refs.
Never copy credentials or real browsing data into logs or committed reports.
Promoted upgrades also add a tracked entry to `docs/upgrade-history.md`.

Use `PROMOTED`, `NO_UPDATE`, `AHEAD_OF_STABLE`, `DEFERRED`,
`DEFERRED_PROMOTION`, `FAILED_DISCOVERY`, `FAILED_REBASE`, `FAILED_SYNC`,
`FAILED_BUILD`, `FAILED_VALIDATION` or `FAILED_PROMOTION`. A successful scheduler
launch is not proof of a promoted browser. Scheduled precheck deferrals appear
in Orca as `skipped_precheck` and do not create an agent report.
Record `FAILED_PUBLICATION` independently when local promotion succeeded but
verified RPM publication did not; keep the local and remote outcomes distinct.

The checked-in prompt is `automation/weekly-brave-upgrade.prompt.md`; scheduling
metadata and the automation ID are in `automation/weekly-brave-upgrade.json`.
An `automation_id` of `null` means the job is not registered: create it with the
Orca CLI from that config and prompt, then record the returned ID there.
Orca stores a copy of the prompt, so editing the prompt file alone does not update
the stored prompt; keep `prompt_sha256` equal to the file's SHA-256. Runbook edits
are picked up because every run reads this file. Apply intentional prompt/schedule
changes with the Orca CLI and read them back.

Resolve the CLI through the installed orca-cli skill. Useful commands are:

```text
<orca-cli> automations show <automation-id> --json
<orca-cli> automations runs --id <automation-id> --json
<orca-cli> automations run <automation-id> --json
```

Run now starts the real upgrade process and intentionally bypasses the scheduler
precheck. The agent must still execute all availability and validation gates.
The weekly setup does not start an upgrade immediately while the initial build
is running.

## References

- [Brave source update and dependency workflow](https://github.com/brave/brave-core#update-brave)
- [Official desktop Brave releases](https://github.com/brave/brave-browser/releases)
- [GitHub release metadata API](https://docs.github.com/en/rest/releases/releases#get-the-latest-release)
- [Git rebase and explicit upstream transplantation](https://git-scm.com/docs/git-rebase)
- [Local source and build notes](source-checkouts.md)
- [Current implementation and validation status](implementation-status.md)
