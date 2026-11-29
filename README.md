# Frankenbrowser

An experiment to bring Zen Browser's usability and customization to Brave's
Chromium foundation (Blink/V8 plus Brave's browser integrations).

**Status: native workspace/container integration and controls implemented.
The Linux development browser builds and launches; policy, service, container
and focused native browser tests pass. This remains an experimental prototype.**

The intended result is Zen's interaction model running on Brave's foundation.
Zen's Firefox-dependent interface cannot be connected directly to Blink; this
requires a browser-interface port, with selective reuse of Zen code and assets.

- [Implementation status](docs/implementation-status.md): code, tests and next integration steps.
- [Implementation plan](docs/implementation-plan.md): architecture, feature mapping, milestones, acceptance criteria.
- [Source and build notes](docs/source-checkouts.md): revisions, prerequisites, next build steps.
- [Agent build guide](docs/agent-build-guide.md): reconstruct, patch, build and verify from a fresh root-only clone.
- [Weekly Brave upgrades](docs/upstream-upgrades.md): release selection, candidate builds, validation, promotion and rollback.
- [Upgrade history](docs/upgrade-history.md): promoted upstream upgrades and patch-series changes.
- [RPM building and publishing](docs/rpm-publishing.md): validated packages and the local Gitea registry.
- [Essentials](docs/essentials.md): workspace app tiles, editing, unloading and persistence.
- [Source lock](sources.lock.json): exact revisions inspected.

## Repository and packages

Frankenbrowser is maintained by Daniel Selinger at
<https://git.apps.local.slite.org/daniel/frankenbrowser>
(`ssh://git@git.apps.local.slite.org:22222/daniel/frankenbrowser.git`). It started
as a joint project with Armin Walland.

Validated RPMs for openSUSE are published to the `daniel` package registry on the
same Gitea:

```sh
sudo zypper addrepo https://git.apps.local.slite.org/api/packages/daniel/rpm.repo
sudo zypper refresh
sudo zypper install frankenbrowser
```

## Product rule

Each workspace owns one isolated container. Work shows only Work tabs; Home
shows only Home tabs. New tabs automatically use the active workspace's
container. Creating a workspace creates its container; editing preserves its
identity; deleting it closes all its tabs and deletes its container/site data.
Pins and Essentials are workspace-local too.

## Source layout

```text
frankenbrowser/              Plans, build tooling, source lock and exported patches
  zen/                      zen-browser/desktop reference checkout
  brave/
    src/
      brave/                brave/brave-core implementation base
      ...                   Chromium and dependencies after Brave initialization
  docs/
```

The upstream checkouts are independent Git repositories, ignored by the root
repository. They are shallow source snapshots with their original remotes;
the Zen reference is unmodified. Browser changes are committed on the
`frankenbrowser` branch in `brave/src/brave`, with the revision recorded here.
The corresponding commits are retained in `patches/` so this repository preserves
the implementation as well as the source lock. The root repository alone is
not a complete browser source bundle.

Initial target: Linux desktop. Windows/macOS follow once
the core interaction model works. Performance improvements must be measured,
not assumed from changing engines.

## Run workspace policy tests

```sh
python3 scripts/test-workspaces.py
python3 scripts/test-workspaces.py --compiler clang++ --sanitize
```

These compile the actual C++ policy without requiring a Chromium build. The
Chromium preference/service suite covers persistence and asynchronous deletion too.

## Build and launch the prototype

Starting with only this repository? Follow the [agent build guide](docs/agent-build-guide.md)
to fetch the pinned sources and apply the patches. An AI assistant can start at
`AGENTS.md`; the Zen checkout is optional.

With the pinned sources and dependencies initialized:

```sh
python3 build/linux/build-browser.py --build-image \
  --target brave,workspace_browser_tests,workspace_container_tests,workspace_service_tests
python3 scripts/test-browser-workspaces.py
python3 scripts/run-frankenbrowser.py
```

The launcher enables isolated workspaces and stores normal browser data in
`~/.config/frankenbrowser` (or `$XDG_CONFIG_HOME/frankenbrowser`). Use
`--user-data-dir /path/to/data` for another location, or `--profile test-name`
for a separate test profile under this checkout's `profiles/` directory.
The native workspace button creates, switches, renames and
deletes workspaces. Vertical tabs have a centered workspace switcher at the bottom;
Ctrl+1–9 follows the saved workspace order. Use each workspace's three-dot menu
to edit its name, icon and color or move it earlier or later. A workspace color
tints the whole browser window while that workspace is active. Hover a
workspace icon to see its full name and shortcut. This prototype retains
Brave's branding and UI foundation; the broader Zen interface port remains
ahead. See the build notes for details
and the implementation status for current limitations.

Brave's component, extension and filter-list servers require a private key, so
Frankenbrowser updates Chromium components and extensions from Google's public
services and turns off features that depend on Brave-hosted data: Shields ad
blocking, debounce, webcompat exceptions, Brave's HTTPS-upgrade exception list
and Brave's MV2 extension toggles. The build helper also compiles out Leo AI chat,
Wallet, Rewards, News, Playlist, Tor, PSST, Brave's usage ping and local AI
(`--full-brave-features` restores upstream defaults). Safe Browsing is currently
unavailable. For DRM video, enable Widevine in `brave://settings/extensions` and
restart. Shields keeps fingerprinting, cookie and script protection; use an
extension such as uBlock Origin Lite for ad blocking.

Right-click a website tab and choose **Add to Essentials** to make a saved tile
above the vertical tab list. Each workspace owns its tiles and their login
container. See [Essentials](docs/essentials.md) for editing, resetting and unloading.
