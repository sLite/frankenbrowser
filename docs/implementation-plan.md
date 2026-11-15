# Frankenbrowser implementation plan

## Decision and feasibility

Build a Brave-derived browser that reproduces Zen's interaction model, with
**isolated workspaces as the first functional priority**. Each workspace owns
exactly one container: Work and Home are separate tab sets and site identities.
This explicit requirement takes precedence over Zen parity wherever they differ. This incorporates the
user's explicit fallback: modify Brave's UI to behave like Zen, especially its
workspaces, if replacing Firefox inside Zen is impractical.

A literal engine transplant is not a practical implementation strategy. Zen's
interface depends on Firefox's privileged DOM/XUL, XPCOM, browser globals,
preferences, actors and session machinery. Removing Gecko removes infrastructure
that runs the interface itself. Retaining it while embedding Chromium would
produce a two-engine browser and a large integration burden. Reimplementing that
infrastructure would effectively be another browser-platform project.

Porting Zen behavior onto Brave is technically feasible based on the inspected
code. Exact behavior is a testable goal, not an established guarantee. Binary
compatibility with Firefox extensions, arbitrary userChrome.css, and existing
Zen mods is a separate problem and cannot be promised. Preserve usability and
configuration capabilities; identify incompatible files and offer migrations.

Brave supplies a Chromium browser, not a standalone replacement rendering
library. Keep Blink, V8, the browser process, renderer sandbox, navigation,
networking, extensions, and Brave integrations together. Keep engine changes
minimal so security updates remain tractable.

## Findings in the checked-out code

All paths below are relative to the project root and refer to the locked SHAs.

| Area | Zen reference | Brave reuse and remaining work |
| --- | --- | --- |
| Vertical tabs | `zen/src/zen/common/modules/ZenVerticalTabsManager.mjs`, `zen/src/zen/tabs/` | `brave/src/brave/browser/ui/tabs/public/vertical_tab_controller.h` and `browser/ui/views/frame/vertical_tabs/` already handle vertical layout, side choice, floating/collapsed behavior; adapt Zen's layout and interactions. |
| Workspaces | `zen/src/zen/spaces/ZenSpaceManager.mjs`, `ZenSpace.mjs` | `brave/src/brave/browser/workspaces/workspace_service.h` saves/restores all profile windows/tabs. Its feature is disabled by default and explicitly phased. This is not live Zen workspace switching. Reuse suitable persistence helpers only. |
| Essentials and pins | `zen/src/zen/tabs/ZenPinnedTabManager.mjs` | Extend tab metadata and commands; ordinary Chromium pinning alone does not model Essentials and workspace-local pins. In Frankenbrowser, both remain workspace-local. |
| Split views | `zen/src/zen/split-view/ZenViewSplitter.mjs` | `brave/src/brave/browser/ui/views/frame/split_view/` and `browser/ui/views/split_view/` provide useful implementations/tests. Prove Zen's nested layouts and four-tab behavior separately. |
| Containers | Zen space manager's container preferences | `brave/src/brave/browser/containers/`, `components/containers/`, `docs/containers/session_persistence.md` already implement isolated partitions and restore. Enabled by default in this snapshot; validate semantics, do not rebuild blindly. |
| Folders | `zen/src/zen/live-folders/` and folder modules | Brave's tree-tab collections offer a starting point; opener trees are not automatically Zen folders or live folders. |
| Compact mode | `zen/src/zen/compact-mode/` | Extend Brave frame layout/focus mode and hover behavior. Match drag regions, popup placement and keyboard focus. |
| Glance | `zen/src/zen/glance/ZenGlanceManager.mjs` | Use a browser-managed preview WebContents with correct navigation, permissions, lifetime and promotion-to-tab behavior. |
| Customization | `zen/src/zen/mods/`, `zen/src/zen/tokens/`, `zen/prefs/` | Port reusable tokens, assets and preference semantics. XUL selectors and XPCOM stylesheet loading require replacements. |
| Persistence | `zen/src/zen/sessionstore/`, `zen/src/zen/tests/spaces/` | Extend Chromium/Brave session handling, rather than maintaining a second independent URL-only session store. |

The above is static inspection, not evidence that these integrations already
compile or behave correctly together.

## Architecture

```mermaid
flowchart TD
    UI[Zen-style sidebar, workspace controls and customization]
    UI --> Controller[Frankenbrowser commands and workspace controller]
    Controller --> Tabs[Brave / Chromium tab model and session services]
    Controller --> Prefs[Workspace metadata, preferences and themes]
    Tabs --> Content[Native WebContents and content views]
    Content --> Engine[Blink / V8 / Chromium processes]
    Tabs --> Brave[Brave containers, Shields and extensions]
```

Keep one authoritative browser-side tab model. UI components observe it and send
validated commands; no competing JavaScript tab ownership. Actual websites
remain native WebContents, never iframes inside a sidebar page. Chromium owns
navigation, process isolation, permissions, downloads and renderer lifetime.

Start by extending Brave's native Views interface for the workspace proof. In
parallel as a *milestone*, not an assumption, prototype a trusted HTML/CSS WebUI
sidebar hosted in a native view with a narrow typed Mojo interface. This could
support a customization model closer to Zen while preserving native page views.
Measure keyboard/IME behavior, drag/drop, accessibility, popup anchoring, memory
and latency before choosing the final sidebar renderer.

Use native Views if the HTML sidebar fails those gates, but explicitly record
that arbitrary CSS customization would then need a different supported API.
A purely native restyling does not satisfy “everything is customizable” by itself.
Do not spend months on cosmetic parity before resolving this architecture choice.

Proposed new modules (not created yet):

- `brave/src/brave/components/frankenbrowser/`: portable metadata/schema and logic.
- `brave/src/brave/browser/frankenbrowser/`: profile services, commands, session adapters.
- `brave/src/brave/browser/ui/views/frankenbrowser/`: native sidebar/frame integration.
- `brave/src/brave/browser/ui/webui/frankenbrowser/`: optional trusted WebUI adapter.

Prefer additions within Brave and existing extension points; use its
`chromium_src/` overrides and narrowly scoped patches only where necessary.
Maintain changes as a small commit series on a Frankenbrowser branch, preserving
upstream attribution. Keep the Zen checkout as the behavioral reference.

## Workspace design: the first substantial feature

### Product contract: workspace equals container

The user has specified a stricter model than the initial Zen parity proposal.
Workspace and container are one user-facing object with a mandatory one-to-one
relationship. There is no independent container picker, optional binding, shared
Essentials section, or uncontained browsing mode in the normal workspace flow.
Brave's container implementation is the mechanism beneath this workspace model.

- **Create:** create a workspace and its fresh isolated container together. If
  either step fails, do not expose a partially initialized workspace.
- **Edit:** rename, recolor, change icon or reorder without changing identity,
  losing logins, replacing the container or relocating tabs.
- **Switch:** show only the active workspace's tabs and content. This includes
  pins, Essentials, split panes, previews, tab search and keyboard tab switching.
  Preserve background tabs and their state without reloading on a switch.
- **Open:** opening a new tab in Home automatically creates it in Home's container;
  opening one in Work uses Work's container. Assign the partition before the first
  navigation. No manual container selection or corrective tab moving is needed.
- **Delete:** close every tab belonging to the workspace, remove its container
  and associated site data, and remove the workspace. This includes background
  tabs, popups, previews and tabs in other windows. Other workspaces are unaffected.

The initial multi-window design uses one active workspace across normal windows,
so Work and Home cannot remain visible side by side. Switching applies to all
workspace windows, hides inactive popups/previews and restores only the selected
workspace's content. This is a design default inferred from “never visible at the
same time”; test window activation and OS window previews as well as tab strips.

Background pages may remain alive; hiding them does not mean discarding their
state or suspending all network activity. Workspace containers are intended to
isolate site identities and storage. Audit the scope of Brave's implementation:
profile-wide history, passwords, extensions and settings are not automatically
isolated by a storage partition. Browser UI suggestions must not surface another
workspace's tabs or browsing entries. Do not describe this as complete profile
isolation until these services have been evaluated and scoped appropriately.

### Model and routing invariants

Use a stable workspace UUID and mandatory unique container UUID, with ordered
name/icon/theme metadata. Persist the association; renaming must not change the
storage key. Track the active workspace and last selected tab for each workspace
and window. Every tab has one workspace owner and its owner's container identity.
Pins, Essentials, folders and splits are local to that owner.

The provisional implementation keeps background-space tabs in the authoritative
TabStripModel, with a workspace-aware projection for visible UI and commands.
All mutation goes through the model API. Filtering painted tabs alone is
insufficient: selection, Ctrl+Tab/MRU, search, drag/drop, accessibility, session
restore and extension-triggered activation must respect workspace visibility.

Centralize tab creation and navigation routing:

1. User-created tabs, bookmarks, address-bar navigation and links from outside
   the browser use the active workspace at dispatch time.
2. Child tabs, popups and previews inherit the opener's workspace/container,
   even when the opener is currently in the background. They must not appear in
   the foreground workspace or steal focus across workspaces.
3. Restore and undo-close use persisted workspace/container IDs. A missing or
   deleted identity must never fall back to the default partition or another
   workspace. Activating an existing tab in a different workspace requires a
   full workspace switch, never a mixed display.
4. Audit extension-created tabs and all auxiliary WebContents creation paths.
   Prefer a valid opener identity; otherwise use the active workspace. Validate
   the identity browser-side, including delayed navigation after deletion.

Switching workspace never changes a live tab's partition. Cross-workspace tab
moves are not required for the initial product and should not be exposed as
simple reparenting. If added later, an explicit “open URL in workspace” operation
creates a new tab in the destination identity; it cannot carry cookies or live
page state across containers. Normal tab creation always does the right thing.

Persist workspace/tab associations with Chromium/Brave session services and
versioned metadata. Keep one authoritative model, not an independent URL-only
session store. Test the existing container implementation for cookies, local
storage, IndexedDB, service workers, permissions, popups, downloads and restore.

### Workspace deletion lifecycle

Implement deletion as a recoverable operation rather than a sequence of unrelated
UI actions. Show a confirmation naming the workspace and explaining that its tabs
and saved site sessions will be removed. This is planned browser behavior, not
permission to delete any existing user data during development.

1. Resolve any tab-close/beforeunload cancellation before committing deletion.
   If cancelled, retain the workspace and container; do not erase their storage.
2. Persist a deleting/tombstoned state and prevent further tab creation,
   background popup creation or navigation into that identity.
3. Close all owned content across windows and stop/release its partition users.
   Cancel associated in-flight work that could repopulate the container.
4. Clear its persistent site storage and remove the container through the
   appropriate browser services. Await completion; if cleanup fails, retain the
   tombstone and retry, without making the workspace usable again.
5. Remove workspace metadata and saved/undo-close entries that could resurrect
   it. Keep enough deletion state for crash recovery and stale-session rejection.

Deleting the active workspace selects another existing workspace. If the last
workspace is deleted, show a workspace-creation screen; do not silently create
uncontained tabs. Previously downloaded files outside the browser's container
storage are not deleted. Treat storage cleanup as logical deletion, not a claim
of secure physical erasure.

### First demo and acceptance gate

Create Work and Home through the UI. In each, open the same test site and sign
in as different users; include a Gmail-style real-world login smoke test. Add
three ordinary tabs and a pinned tab per workspace. Rename and reorder Work,
then verify its tabs and login remain intact.

Switch repeatedly using mouse and keyboard. Only the active workspace's tabs,
pins, Essentials and content may appear. Open tabs via shortcuts, links,
bookmarks, external URLs and popups; verify the container was correct before
navigation, without manually moving tabs. Preserve form text, scroll and history
without reloads on switching. Verify background-created tabs remain with their
opener and do not expose another workspace.

Restart and undo-close: each restored tab retains its workspace and login.
Delete Work: all Work content closes, its container/site data disappear, Home
remains signed in, and restart/undo-close cannot resurrect Work. Recreate a
workspace named Work: it has a fresh identity and is signed out. Inject crashes
at deletion stages and verify cleanup resumes. Test cancelled deletion, cleanup
failure, deleting the last workspace and multiple windows.

Run 50-tab and 200-tab fixtures across two workspaces. Proposed initial target:
p95 input-to-visible-workspace <=100 ms for warm switching on one fixed machine,
measured against Zen and unmodified Brave. This is a target, not a measured
result. Require no missing, duplicated or misassigned tabs after normal restore
and injected crashes, and no cross-workspace login or tab exposure.

## Milestones and exit criteria

| Stage | Work | Exit criterion |
| --- | --- | --- |
| 0 — completed discovery | Check out Zen/Brave, record revisions, inspect integration points and write this plan | Clean source snapshots and explicit architecture risks recorded |
| 1 — reproducible baseline | Provision toolchain, sync pinned Chromium/DEPS, compile unmodified Brave; capture Zen behavior and baseline timings | Browser launches with sandbox and separate profile; repeatable build instructions and baseline artifacts |
| 2 — workspace proof | Mandatory workspace/container ownership, automatic routing, tab projection, create/edit/delete and restore; implement the demo above | Only active workspace content is visible; login isolation, automatic routing and deletion/recovery tests pass |
| 3 — customization decision | Build HTML sidebar spike; compare with native implementation; prototype tokens, shortcuts and preference import | Explicit choice supported by performance, accessibility and interaction evidence; document mod compatibility boundaries |
| 4 — Zen daily workflow | Remaining workspace polish, workspace-local pins/Essentials, folders, compact mode, split view, Glance, customizable shortcuts and appearance | Behavior checklist passes against the workspace contract and applicable Zen reference; multi-window and crash tests pass |
| 5 — migration and hardening | Import supported Zen data, settings and themes; refine mods; extensions, downloads, media, permissions, accessibility | Repeatable migration with backups and rollback, daily-use test suite, no profile corruption |
| 6 — distribution and upkeep | Own branding/profile paths/update channel, packaging, platform ports, ongoing upstream rebases | Installable builds with tested update/rollback process and security-update maintenance procedure |

Stages 2 and 3 are deliberate feasibility gates. If tab projection or the sidebar
renderer proves unsuitable, revise that design before expanding feature scope.
Estimate build and workspace effort after stage 1; full desktop parity is a
multi-month engineering effort, not a credible weekend engine swap. Cross-platform
polish and indefinite upstream maintenance are separate continuing costs.

## Validation and performance

Use Brave's existing C++ unit/browser/interactive test infrastructure. Port Zen
behavioral cases rather than attempting to run Firefox mochitests on Chromium.
Test workspace transitions as state-machine operations, including restore at
intermediate failure points, unknown workspace IDs, corrupt metadata and schema
upgrades. Run relevant existing vertical-tab, container and split-view tests.

Compare optimized builds on identical hardware, sites and profiles, with matching
blocking settings. Separate page-engine benchmarks from browser-interface latency.
Measure startup, workspace switching, tab operations, frame timing, renderer/browser
memory and CPU for realistic workloads. Record warm/cold runs and distributions;
retain raw traces. Set final regression budgets from these measurements. Brave's
engine choice does not itself prove the fork will feel faster.

For interface parity, maintain screenshots and interaction recordings alongside
a behavior checklist; verify focus, screen-reader output, IME, Wayland/X11,
HiDPI, RTL, fullscreen and drag/drop. A visually similar sidebar is not sufficient.

## Compatibility and ongoing maintenance

- Zen mods: classify CSS as portable, translatable or unsupported against the
  chosen sidebar surface. Version the supported DOM/tokens API. Keep customization
  away from untrusted page execution and privileged browser command dispatch.
- Extensions: use Chromium extensions; Firefox-only APIs and extension state need
  separate migration or replacements. Browser tabs must retain normal extension visibility.
- Profile import: read copies of Zen data. Initially import bookmarks, URLs,
  workspace metadata and mapped preferences. Cookies/passwords/extension state
  require dedicated compatible importers; never point Brave at a Firefox profile.
- Services: inventory Brave-specific network dependencies and build flags. Keep
  Shields/security behavior, then choose optional product features deliberately.
  Do not assume production Sync, API keys, DRM or update services work in a fork.
- Source provenance: preserve MPL headers and third-party notices; review the
  actual licenses and branding requirements before redistribution. Use distinct
  product identity, profile directory and update endpoints.
- Rebases: continuously test the supported Brave/Chromium line, keep patch count
  visible, and prioritize security updates over feature work. Record tested
  upstream revisions and toolchains for every release.

## Current position

Stage 2 is complete: workspaces own containers, route new tabs automatically,
project tabs and survive restart and deletion, behind a development feature
flag. Stage 1's build and launch work is done, but Zen baseline timings and
behavior recordings were not captured. Parts of stage 4 (workspace-local pins
and Essentials, colors) and stage 6 (Linux RPM packaging, the upgrade runbook)
exist. The stage 3 sidebar decision is open; current controls are native views.
See [implementation status](implementation-status.md) for details.
