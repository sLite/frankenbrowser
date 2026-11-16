# Implementation status

Frankenbrowser now has a native Brave implementation of isolated workspaces,
behind the `FrankenbrowserWorkspaces` development feature. This is an experimental
browser fork. Linux component and non-component builds, focused native integration
tests and sandboxed desktop checks passed. RPM 1.102.8-3 upgraded release 2
and passed installed workspace/icon/Essentials checks in an isolated openSUSE
Tumbleweed container on 2026-11-14.
The broader Zen interface remains ahead.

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
- Workspace tabs omit the redundant container icon and its reserved space,
  including pinned and vertical tabs. The address bar retains its workspace badge.
- Essentials are workspace-owned saved app tiles at the top of the vertical tab
  bar, backed by native pinned tabs and the workspace's container. Clicking reuses
  a page or opens its pinned address; closing/unloading leaves the tile. Tiles can
  be edited, reset to their pinned address, given the current page as pinned
  address, reordered by drag or menu, and removed without closing their
  live page. Session metadata follows native tab handles through discard and
  restore. Version 1 workspace preferences migrate with their identities intact
  and a saved pre-upgrade snapshot. See [Essentials](essentials.md).
- Ordinary pinned tabs record their address when pinned. Their context menu
  offers Reset to pinned address and Use current page as pinned address. The
  address is kept in session data across repeated restarts (a three-stage
  restart test covers a restored tab that navigates away) and cleared on
  unpinning; tabs pinned before this change adopt their restored page.
  Unload page discards a pinned tab's page while keeping the tab; an active
  tab first hands selection to the nearest tab of its workspace.
- The vertical pinned/unpinned separator shows whenever unpinned tabs do, even
  without pinned tabs, and ends in a Zen-style Clear button. It closes the
  active workspace's unpinned tabs as a restorable bulk close and keeps selected
  tabs, the active split and tabs playing audio, in Picture-in-Picture or
  capturing media. A collapsed strip shows only the line, which is one physical
  pixel and shares a mid-contrast color with the line above the new tab button.
- The vertical tab bar has a fixed, centered bottom workspace switcher with
  selectable icons and an active highlight. Hovering an icon shows the full workspace name
  and its numbered shortcut; accessible names carry the same information.
  Fifteen built-in icons are available when creating or editing a workspace.
  Workspace management uses the top
  toolbar button, including with collapsed tabs; its popup is 526 pixels wide.
  Overflow scrolls horizontally, and the active workspace is brought into view
  automatically.
  Icon choices persist as optional version-2 display metadata. Missing, unknown
  or malformed icon metadata falls back to a folder without replacing a workspace
  or container. Existing workspaces start with that default until edited.
- Workspaces can have an optional color: no color or one of twelve presets
  spaced evenly by hue. While a colored workspace is active, every normal window
  of the profile derives its theme from that color, overriding an installed
  theme; in dark mode it uses Brave's darker surfaces, slightly lifted so the
  hue stays visible. Tab hover backgrounds, outlines and focus rings take the
  workspace hue; workspace tabs skip Brave's container accent, which would
  repeat the workspace in a fixed container color. Essentials tiles follow the
  vertical tabs: the selected tile uses the active tab's background, hovered
  tiles the tab hover color, and the others share the pinned tabs' outline and
  side margin. Switching to an uncolored workspace restores the normal theme.
  The address bar's container chip shows the workspace's icon, tinted with the
  theme's workspace-derived tonal colors, or in the neutral chip style when the
  workspace has no color. Colors persist as optional `#rrggbb` metadata; invalid
  values are dropped without affecting the workspace.
- Ctrl+1 through Ctrl+9 selects the corresponding workspace in the saved order,
  replacing numbered tab selection when isolated workspaces are enabled.
  Workspace row menus offer Move earlier / Move later; reordering preserves
  container identities, live tabs and selection. Missing positions do nothing;
  deleted and pending-deletion workspaces never consume a numbered position.
- Settings → Content now shows the workspace-owned containers, names and icons
  instead of Brave's independent default container list. Creation, editing,
  deletion/retry and ordering use the same workspace service as the toolbar.
  Order changes validate the complete set before one preference update. The
  independent container toggles and new-tab target picker are hidden, and their
  mutation endpoints reject changes while workspace mode is enabled. Other
  settings clients receive live workspace container/active-target updates too.
- Private windows retain native tab creation, numbered tab selection, navigation
  and last-tab closing. They bypass workspace assignment and use their own
  in-memory storage; explicit private destinations drop a regular workspace
  partition before Chromium changes profiles. Workspace and Essentials controls
  remain unavailable in private profiles.
- DevTools frontends are recognized as browser-owned UI. Docked and undocked
  tools can inspect regular and private tabs; undocked tools remain visible
  across workspace switches. Website navigation still requires a ready workspace
  identity in regular profiles.
- Native tab layout and visibility, keyboard traversal, MRU cycling, open-tab
  search and omnibox open-tab results project the active workspace. Switching
  preserves live WebContents and remembers the selected tab per window/workspace.
  Without a remembered tab, such as after a restart, a workspace opens its first
  Essential.
  Semantic tab search also filters its inputs and discards results after a switch
  in builds with local AI (`--full-brave-features`).
- Single-tab and bulk close paths leave a replacement in the current workspace.
  Bulk close and duplicate-tab commands filter out other workspaces. Workspace
  deletion uses a separate path that closes all of its owned tabs and popups.
- Deletion first persists a blocked identity, waits for tab closure (including
  beforeunload cancellation), persists the storage-cleanup checkpoint, clears live
  partition data and removes its directory. Cancellation preserves site data;
  cleanup failure remains retryable. Startup resumes interrupted deletion.
- Workspace-owned idle containers survive Brave's orphan cleanup. Deleted IDs
  remain tombstones so stale session state cannot revive their identity.
- Builds without Brave service credentials use Chromium's public Chrome Web Store
  endpoint for extension installation and updates. Brave's private extension
  proxy requires authentication and otherwise returns HTTP 403. Standard
  extension signature and permission checks remain enabled.
- Component updates use Chromium's public updater (`updater_prod_endpoint`), so
  CRLSet, PKI metadata, file-type policies, safety tips and Chromium's other
  allowed components stay current. Without Brave service credentials, Brave-hosted
  components are not registered, and component packages and spell-check
  dictionaries download from Google's CDN instead of Brave's key-protected
  redirector, so no request reaches Brave's component server.
  Features that only work with their data are off: Shields ad/tracker blocking
  controls and filter-list settings are hidden, and the element picker, webcompat
  exceptions, debounce and Brave's MV2 extension toggles are disabled. HTTPS
  upgrades no longer wait for Brave's exception list; they upgrade every host and
  fall back to HTTP. Fingerprinting, cookie, storage and script protections remain.
  The build helper compiles out Leo AI chat, Wallet, Rewards, News and Playlist
  to reduce build cost, and Tor, PSST, Brave's usage ping and local AI
  (semantic history/tab search) because they need Brave's servers. Widevine installs from Google after
  opting in under Settings → Extensions and restarting. Safe Browsing and network
  geolocation still route to Brave's key-protected proxies and do not work. Use an
  extension such as uBlock Origin Lite for ad blocking.
- Profile-owned extension UI pages and popups can load without a workspace
  container, as browser settings already do. Website navigations still require
  a ready workspace identity; extensions and their own settings remain shared
  across the browser profile.
- The RPM's desktop entry and `frankenbrowser` command use a shell launcher that
  enables workspaces and execs the native binary. Its filename is separate from
  the executable to prevent installer collisions; no Python launcher is used.

Production code lives in `brave/src/brave/components/frankenbrowser/workspaces/`
and `brave/src/brave/browser/frankenbrowser/`, with integration changes to Brave's
container services, native workspace views, tab strip and Chromium overrides.
The branch is `frankenbrowser`; the root repository retains exported commits in
`patches/` and exact revisions in `sources.lock.json`.

## Verification

Log and evidence paths below are in the ignored `artifacts/` directory of the
workspace that ran each check; other workspaces do not have them.

Passed:

- 18 production policy scenarios, compiled with warnings as errors, using both
  GCC and Clang with AddressSanitizer/UndefinedBehaviorSanitizer.
- 20 real Chromium preference/service tests, covering persistent identity,
  deletion ordering, cancellation, cleanup retries, corruption and startup
  recovery of an interrupted deletion, reorder persistence and mutation blocking.
  Essentials tests cover preference migration/backup, malformed records, saved
  edits/order, ownership and deletion cancellation/completion.
  Icon checks cover atomic name/icon edits, restart persistence, blocked deletion
  mutations and safe fallback for missing, unknown or malformed display metadata.
- Direct compilation with Brave's pinned Chromium compiler/flags of the browser
  controller, navigation adapters, native views, layout and tab-model overrides,
  search integrations and focused browser tests.
- The custom Chromium patches apply cleanly to the pinned Chromium source.
- 72 container tests, including registry-backed identities, retaining idle
  workspace storage and hiding independent container controls.
  Settings checks cover real container IDs, live changes from other controls,
  persistent name/icon edits, atomic reorder validation, legacy mutation guards,
  cancelled deletion, cleanup failure/retry, busy state and unavailable services.
- 57 focused native browser checks (including PRE_/restart pairs) for
  automatic Work/Home assignment, cookies, blank-tab identity,
  preserving live tabs, native visibility and keyboard selection, background
  openers, closing the last visible tab, bulk close, omnibox results and deletion.
  A PRE_/restart pair checks that the active workspace and both login identities
  survive a browser restart; semantic search has a switch-during-query test
  (built only with local AI).
  Native accelerator dispatch checks numbered workspace selection, absent
  positions and the ninth workspace with ten available. Footer checks cover
  visible button bounds, centered buttons, clicking, active styling, saved
  ordering and the tab viewport reserved above it. The restart pair also verifies saved order.
  Pinned vertical tab checks click every shown pinned tab after pinning, after
  widening the strip and after a restart with hidden pinned tabs of another
  workspace. A tab bound to an Essential leaves an overflowing strip at once,
  and Unload page keeps a pinned tab while discarding its page. Hidden pinned
  tabs leave no gap above unpinned tabs at any strip width.
  Clear checks cover kept selected, audible and other-workspace tabs, the
  separator's placement with and without pinned or unpinned tabs, hit testing,
  a button click and a collapsed strip.
  Extension checks cover the public update endpoint in a build without Brave
  service credentials and a real installed test extension's native popup.
  Keyless-service checks cover skipped Brave-hosted component registration,
  the component update source, Google downloads bypassing Brave's redirector,
  disabled list-dependent features and HTTPS upgrades without Brave's exception
  list. A headless check installed all ten Chromium components and the en-US
  spell-check dictionary from Google.
  Pinned-address checks cover recording on pin, the tab context menu, resetting,
  adopting the current page, clearing on unpin, Essentials' saved address,
  adoption by previously pinned tabs and a PRE_/restart pair.
  Workspace color checks cover the native swatch picker, that switching
  between colored workspaces changes the window's rendered toolbar and frame
  colors and restores the normal theme, that every preset renders distinct
  dark-mode frame, hover and focus hues, and the chip's workspace lookup.
  A vertical-tab check ensures live, hidden Essentials do not clip the first
  unpinned tab, and another that the strip keeps its position when the new tab
  page's bookmark bar appears. Workspace tabs are checked to skip Brave's
  container accent, and Essentials tiles to share pinned tabs' edges, outline
  and hover color.
  Linux package-channel checks verify independent default profile directories,
  including stable builds with `is_official_build=false`.
  Essentials checks cover reuse/reset/unload/demotion, separate workspace cookies,
  workspace deletion, discarded WebContents, beforeunload cancellation, shelf
  visibility/clicking/drop ordering and session restoration of current navigation
  while dormant tiles stay unloaded.
  Workspace selector checks verify icon-only buttons, full hover names, shortcut
  updates after reorder/rename, and native icon-choice callbacks.
  Private-window checks exercise initial/new tabs, the plus button, Ctrl+T,
  numbered tab selection, closing the last tab, HTTP redirects, no-loader commits
  and cookie/partition isolation, including a private destination opened from a
  regular workspace. DevTools checks load docked/undocked frontends for regular
  and private targets and retain undocked visibility across workspace switches.
- Complete component browser/test linking and a native desktop launch using the
  development launcher and a separate profile. The expected local test page
  loaded with the browser sandbox enabled.
- Native desktop preview of the bottom switcher in an expanded vertical tab bar.
- Native Essentials desktop checks in light/dark themes and expanded/collapsed
  vertical tabs. Actual mouse input added/removed a tile, edited its name, dragged
  its order and closed/reopened its page. Saved preferences retained the edit and
  order, and Home/Work pages kept separate cookies and visibility. The final
  component build/test log is `artifacts/essentials-build-final.log`; desktop
  evidence is under `artifacts/essentials-validation/`.
- Nine build-readiness and ten development-launcher checks. The launcher rejects
  unfinished/failed builds before touching a profile, preventing resource/executable
  mismatches during a rebuild.
- Workspace icon desktop checks cover creating/editing, mouse and keyboard icon
  selection, actual hover tooltips, collapsed sidebars, light/dark themes and
  restart. Saved Home/Work/Study icons and container IDs survived restart; the
  Home cookie survived editing and restarting. Evidence is under
  `artifacts/workspace-icons-validation/`, with the verified component build log
  at `artifacts/workspace-icons-build-final.log`.
- Native settings desktop checks exercised the new page with actual mouse and
  keyboard input: create, edit name/icon, reorder, cancel/confirm deletion, legacy
  endpoint rejection and live observer updates. Names/icons/order survived
  restart; light and dark themes and accessible action/selection names were
  inspected. Evidence is under
  `artifacts/workspace-container-settings-validation/`; the complete final build
  and focused-suite log is `artifacts/workspace-container-settings-verified.log`.
- Live installation of Bitwarden 2026.10.2 through the normal Chrome Web Store
  permission prompt in a separate test profile, followed by its native popup
  loading successfully. Its update request redirected to Google's download
  service and returned HTTP 200; no vault account was used.
- Ten package-launcher checks exercise the actual installer configuration for
  stable/beta/dev/nightly, non-overlapping binary and wrapper paths, command/menu
  targets, feature merging, custom data paths and process exit codes. The real GN
  packaging-file staging target also passed. A staged wrapper launched the
  existing component executable, loaded a test page and initialized a workspace
  without the Python helper. Icon registration runs the real xdg-utils program
  against a disposable icon directory.
  Release-number checks render the real RPM spec and reject invalid values;
  the GN output filename and installer receive the selected release together.
- A separate non-component `Static` browser build passed the same native suites.
  The resulting RPM installed with its dependencies in fresh openSUSE Tumbleweed.
  Its command and desktop entry resolved to the native shell launcher, icons
  registered successfully, shared libraries resolved and the root-owned sandbox
  helper retained mode 4755. An unprivileged installed browser used the default
  Frankenbrowser XDG profile, switched workspaces with Ctrl+1/Ctrl+2, kept Work/Home
  tabs and cookies separate, and preserved both login identities across restart.
  Chromium reported namespace and seccomp sandboxing enabled. The validation
  container had no source tree or build directories mounted.
- Release 2 passed a real RPM upgrade from 1.102.8-1 before its installed-browser
  checks. Installed Essentials stayed unloaded until clicked, reused live pages,
  preserved separate workspace cookies through close/reopen, and restored both
  workspace apps across restart without duplicates. Desktop inspection confirmed
  the wider workspace popup and removal of the redundant footer menu. Evidence
  is under `artifacts/rpm-release-2-validation/`, with the complete build log at
  `artifacts/rpm-release-2-build.log`.
- Release 3 passed the same non-component suites and a real upgrade from
  1.102.8-2. The installed browser saved House/Rocket workspace icons, displayed
  the full workspace name and numbered shortcut on hover, and retained icons,
  Essentials and separate login identities across restart. Namespace and seccomp
  sandboxing remained enabled. Evidence is under
  `artifacts/rpm-release-3-validation/`; the final build segment is
  `artifacts/rpm-release-3-build-final.log`.
  Generated flags, Blink compiler definitions and the resulting binary confirmed
  developer assertions were disabled for this package while production `CHECK`s
  remained present. This removes the fatal developer text-sizing cross-check
  reported on Reddit; the underlying Blink sizing discrepancy remains unresolved.

Initial runtime validation exposed and fixed late workspace-factory registration,
missing blank-tab partitions and loss of the partition during WebUI restoration.
The container suites now use Chromium's component test runner/resources. Allowed
background openers are tested with popup blocking disabled only in the test
fixture. Build/test commands and a manual checklist are in
[source-checkouts.md](source-checkouts.md).

## Remaining work

The Linux workspace prototype is runnable. The following still need hardening or
implementation:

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
  per process, while the workspace registry and active identity persist; after
  a restart other workspaces start on their first Essential.
- Pins and Essentials are filtered by identity. Zen-style Glance/Split View,
  compact chrome and the broader Zen customization model are later
  milestones. Workspace colors tint the theme rather than painting Zen-style
  gradients.
- Full visual/accessibility review and performance measurement remain pending.

The launcher enables the feature and normally uses
`${XDG_CONFIG_HOME:-~/.config}/frankenbrowser`. `--user-data-dir` selects a custom
directory; `--profile` retains separate test directories under `profiles/`.
Existing profiles are not migrated automatically. The feature is disabled by
default in ordinary upstream Brave launches.

Essentials and the workspace icon picker are included in validated RPM 1.102.8-3,
published to the configured Gitea registry with remote header/payload verification.
Releases 1 and 2 remain available. Release 3's local SHA256 is
`3d1e8051691e646abca156cb7786c9cf6c3874aefa2b3d479f7c2cbb2ae4941e`;
its implementation is `6ba40cd891814f98dd450b27205042bdd5709391`.
It is the first published package with developer assertions disabled for
Static/Release builds. The component development build retains upstream diagnostics.

Everything newer than release 3 (workspace-managed settings, private-window and
DevTools fixes, keyless services, pinned addresses, colors, pinned tab unloading
and the vertical-strip fixes) is validated in the component development build.
These changes reach installed packages with the next published RPM.
