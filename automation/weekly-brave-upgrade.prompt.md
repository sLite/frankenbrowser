Perform the weekly Frankenbrowser upstream Brave upgrade for
/home/daniel/git/frankenbrowser.

Read /home/daniel/git/frankenbrowser/docs/upstream-upgrades.md in full and follow
it as the operating runbook. Read applicable AGENTS.md instructions and load the
version-matched orca-cli skill when using Orca. This is an instruction to carry
out the upgrade, not merely describe available updates.

Re-run scripts/upgrade-precheck.py even if this run was started manually: Orca's
Run now bypasses the scheduled precheck. Defer without disrupting any active
build, source sync, validation continuation, agent making changes, or dirty
working checkout. Check earlier automation runs and the upgrade lease before
starting. Do not kill existing jobs or delete caches/output directories.

Discover the latest official stable desktop Brave release from the official
brave/brave-browser release metadata, verify its brave-core tag/commit and pinned
Chromium version, and compare them with sources.lock.json. Never downgrade the
current development snapshot to an older stable version. If no eligible newer
stable release exists, record NO_UPDATE or AHEAD_OF_STABLE for the source check,
then check for a validated but unpublished current Frankenbrowser build. A
publication backlog may be processed without changing or downgrading its source.

For an eligible update, preserve the baseline and replay our changes in a
separate, persistent maintenance checkout with independent Brave/Chromium working
trees. The ignored nested repositories are not included in a root Git worktree;
initialize them explicitly, reusing local immutable Git objects where possible.
Do not point that checkout's source, DEPS, node_modules, generated files or build
output at the working checkout. Use Orca to create/register a maintenance worktree
without launching another agent, if one is needed. Keep all downloaded caches.

Resolve routine conflicts without dropping workspace/container behavior. Sync
the exact engine and dependencies required by the selected Brave revision, build
the browser and focused tests, and wait for them to finish. Run the full acceptance
matrix in the runbook, including login isolation and restart. Implement any
small local staging/launcher support required for the first versioned promotion,
and verify it; never report an unsupported helper option as having worked.

Only after every gate passes, stage and smoke-test an immutable runnable build,
refresh and verify the exported patch series and source lock, preserve rollback
refs, and promote the verified local version as described in the runbook. Recheck
the original source commits, local changes and running jobs before promotion.
Routine local fixes, commits and verified local promotion are authorized by this
scheduled maintenance request. Build the non-component RPM with
build/linux/build-rpm.py, then validate its installation and packaged startup in
a disposable environment with the browser sandbox enabled. Follow
docs/rpm-publishing.md and use scripts/publish-rpm.py with a validation report
bound to the exact RPM hash and selected source lock. Publishing that verified
Frankenbrowser RPM to the Gitea RPM registry configured in the canonical project's
ignored owner-only publish.env is explicitly authorized. Keep credentials at
/home/daniel/git/frankenbrowser/publish.env; pass only its path, never its values,
and do not copy it into worktrees, containers, commits or artifacts. Verify the
remote package content and save the publication receipt. Never delete or replace
an existing package version with different content. The first build for a source
version uses RPM Release 1; different fork builds at the same version need a new
RPM Release. Do not publish to any other destination, push Git branches, create
external PRs, install packages on the host or change the schedule.

On failure preserve the candidate, logs and baseline, and report the failing gate.
Do not bypass tests, disable the browser sandbox, discard workspace features,
claim old test results validate new code, or mark a running build as successful.
Resume an interrupted run only when its ownership and exact candidate state are
known; never overwrite another run's work.

Write artifacts/upgrades/<run-id>/report.md and result.json in the canonical
project. Update the tracked upgrade history when an upgrade is promoted. In the
Orca result state the outcome, old/new Brave and Chromium versions, source SHAs,
test results, candidate/build/report paths, any conflict fixes, whether promotion
occurred, publication status and receipt, and rollback references. If a long build is required, wait and continue
through validation; do not stop at starting a background build.
