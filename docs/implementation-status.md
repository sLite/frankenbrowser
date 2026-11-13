# Implementation status

## First implementation increment

The `frankenbrowser` branch in `brave/src/brave` contains the workspace policy
and Chromium preference adapter. The exact commit is recorded in
`../sources.lock.json`; `../patches/0001-workspace-foundation.patch` reproduces
this increment on the recorded upstream Brave commit.

Implemented in `components/frankenbrowser/workspaces/`:

- Mandatory unique workspace/container associations, with display names separate
  from immutable identity keys.
- Creation, renaming and active-workspace selection. New user actions resolve
  to the active container; background opener actions retain their own container.
- Visibility policy that exposes only the active workspace.
- Deletion transitions: ready -> closing tabs -> clearing storage -> deleted.
  Routing rejects the identity as soon as deletion begins. Failed storage cleanup
  remains retryable. Deleted IDs are retained as tombstones and cannot be reused.
- Versioned snapshot validation and a local Chromium preference adapter that
  preserves selection and deletion progress, rejecting malformed snapshots.
  Preference registration is wired into Brave's container service factory.
- GN targets for the production policy, preference adapter, standalone policy
  tests and Chromium preference tests. Preference tests are included in Brave's
  unit-test dependency graph when containers are enabled.

The policy is the decision layer. Browser adapters still need to execute its
commands: create actual container records, close content, delete site data,
project the tab list and route all navigation entry points. The current code
**does not yet change tab behavior or expose a workspace UI**. Its visibility
predicate is not a browser-side enforcement mechanism until those adapters are
connected. Snapshot tests simulate restoration; they do not demonstrate crash
recovery of a running browser.

## Verification

Passed:

```sh
python3 scripts/test-workspaces.py
python3 scripts/test-workspaces.py --compiler clang++ --sanitize
```

Both run the same 12 production-policy scenarios. The second enables AddressSanitizer
and UndefinedBehaviorSanitizer. Coverage includes Work/Home routing, invisible
background openers, identity-preserving edits, deletion ordering, failed cleanup,
last-workspace deletion, deleted identity rejection, snapshot restore and atomic
rejection of corrupt snapshots. Compilers treat warnings as errors.

Added but not run: five Chromium preference adapter tests, covering empty state,
round-trip selection/deletion state, corruption, rejected writes and tombstones.
The GN graph and browser-side preference registration have not been compiled.
A full browser build is required to validate their integration.

## Build bootstrap

Installed the upstream lockfile's JS dependencies with pnpm 11.11.0 and fetched
depot_tools. Brave initialization has started cloning Chromium at the version
selected by the checked-out Brave source. The initial clone advertises roughly
79 GiB of history before transitive dependencies, so this is a long operation.
No browser compilation has been started.

The host's npm/node wrappers inherited Orca's APPIMAGE variable, which broke
child process invocation. Bootstrap was launched from the project root with:

```sh
env -u APPIMAGE -u APPDIR npm exec --yes --package=pnpm@11.11.0 -- \
  pnpm --dir /home/armin/git/frankenbrowser/brave/src/brave run init
```

The system corepack wrapper also points to a missing `corepack-default`; the
command above avoids depending on it. Do not start a second init while the
current clone is running. If it exits, inspect the existing checkout before
resuming; do not delete downloaded state to restart blindly.

## Next implementation increment

1. Finish dependency sync and compile the baseline plus preference adapter.
2. Add a profile workspace controller backed by this model and real Brave
   containers, ensuring owned idle containers survive orphan cleanup.
3. Connect the navigation hook with an explicit reject path for invalid/deleting
   identities. A missing model result must never mean “use the default partition.”
4. Connect tab selection, visibility and commands before making workspace
   switching available; avoid exposing partial isolation through a feature flag.
5. Add create/edit/delete controls and end-to-end Work/Home tests, including
   login isolation, background popups, restart and deletion during a crash.

Persistence writes must reach disk before destructive side effects. The adapter
provides a single preference snapshot but explicitly requires its caller to await
`CommitPendingWrite` at those boundaries. Browser integration must also handle
beforeunload cancellation and storage-deletion callbacks rather than assuming the
policy state alone has closed or erased anything.
