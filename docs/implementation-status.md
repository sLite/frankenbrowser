# Implementation status

Frankenbrowser now has a native Brave implementation of isolated workspaces,
behind the `FrankenbrowserWorkspaces` development feature. This is an experimental
browser fork; the first complete browser build and native integration tests are
still being validated. It is not yet a verified runnable release.

## Implemented

- Each workspace has an immutable container ID and its own persistent Chromium
  storage partition. Names can change without changing the login identity.
- The profile workspace service persists creation, renaming, selection and
  deletion progress in one local preference snapshot.
- New navigation receives its container before WebContents creation. User actions
  use the active workspace; background openers retain their original identity
  without taking the active workspace's focus. Invalid and deleted identities
  are rejected.
- The existing native workspace button opens live workspace controls, including
  create, switch, rename and delete. Creation switches to the new workspace.
  Independent container pickers are hidden when isolated workspaces are enabled.
- Native tab layout and visibility, keyboard traversal, MRU cycling, open-tab
  search and omnibox open-tab results project the active workspace. Switching
  preserves live WebContents and remembers the selected tab per window/workspace.
  Semantic tab search also filters its inputs and discards results after a switch.
- Single-tab and bulk close paths leave a replacement in the current workspace.
  Bulk close and duplicate-tab commands filter out other workspaces. Workspace
  deletion uses a separate path that closes all of its owned tabs and popups.
- Deletion first persists a blocked identity, waits for tab closure (including
  beforeunload cancellation), persists the storage-cleanup checkpoint, clears live
  partition data and removes its directory. Cancellation preserves site data;
  cleanup failure remains retryable. Startup resumes interrupted deletion.
- Workspace-owned idle containers survive Brave's orphan cleanup. Deleted IDs
  remain tombstones so stale session state cannot revive their identity.

Production code lives in `brave/src/brave/components/frankenbrowser/workspaces/`
and `brave/src/brave/browser/frankenbrowser/`, with integration changes to Brave's
container services, native workspace views, tab strip and Chromium overrides.
The branch is `frankenbrowser`; the root repository retains exported commits in
`patches/` and exact revisions in `sources.lock.json`.

## Verification

Passed:

- 12 production policy scenarios, compiled with warnings as errors, using both
  GCC and Clang with AddressSanitizer/UndefinedBehaviorSanitizer.
- 11 real Chromium preference/service tests, covering persistent identity,
  deletion ordering, cancellation, cleanup retries, corruption and startup
  recovery of an interrupted deletion.
- Direct compilation with Brave's pinned Chromium compiler/flags of the browser
  controller, navigation adapters, native views, layout and tab-model overrides,
  search integrations and focused browser tests.
- The custom Chromium patches apply cleanly to the pinned Chromium source.

Added and awaiting execution in the complete component build:

- Container service tests for registry-backed identities, retaining idle
  workspace storage and hiding independent container controls.
- Focused native browser tests for automatic Work/Home assignment, cookies,
  preserving live tabs, native visibility and keyboard selection, background
  openers, closing the last visible tab, bulk close, omnibox results and deletion.
  A PRE_/restart pair checks that the active workspace and both login identities
  survive a browser restart; semantic search has a switch-during-query test.

A successful object compilation does not establish runtime behavior. The final
link, browser tests and visual checks remain necessary before this prototype is
ready to use. Build/test commands are in [source-checkouts.md](source-checkouts.md).

## Remaining work

The immediate milestone is a runnable, tested Linux workspace prototype. The
following still need hardening or implementation:

- Session restore, reopen-closed-tab, extensions, drag/drop, split views and tab
  groups need comprehensive tests across workspace switches and restart. Basic
  session/container persistence uses Brave's existing machinery.
- Recently closed items are temporarily omitted from tab search because their
  shared-profile metadata has no workspace index yet.
- Failed cleanup remains listed as a retry action and is resumed on restart.
  Deleting the final workspace can close the final browser window; a
  fresh Home workspace is bootstrapped on the next launch.
- Cookie/site storage is isolated. History, passwords, bookmarks and extensions
  still belong to the shared browser profile. Selected-tab memory is currently
  per process, while the workspace registry and active identity persist.
- Pins are filtered by identity, but Essentials, Zen-style Glance/Split View,
  workspace icons/colors, compact chrome and the broader Zen customization model
  are later milestones.
- Full visual/accessibility review and performance measurement remain pending.

The development launcher uses a separate profile under `profiles/`. The feature
is disabled by default in ordinary upstream Brave launches.
