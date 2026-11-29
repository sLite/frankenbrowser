# Source checkouts and build preparation

Pinned source revisions are in `sources.lock.json`. The independent checkouts
are ignored by the project repository; exported Brave commits are in `patches/`.
For a fresh root-only clone, follow the [agent build guide](agent-build-guide.md)
first. The environment and completed-build notes below describe the original
checkout; they do not mean dependencies are included in a new clone.

| Checkout | Upstream | Purpose |
| --- | --- | --- |
| `zen/` | https://github.com/zen-browser/desktop | Unmodified interface reference |
| `brave/src/` | https://chromium.googlesource.com/chromium/src | Chromium 158.0.8127.37 and matching DEPS |
| `brave/src/brave/` | https://github.com/brave/brave-core | Brave 1.102.8 and Frankenbrowser implementation |

Chromium, transitive DEPS, Brave dependencies, JS packages and the pinned
compiler/GN/Rust/Python toolchains have been fetched. Brave patches have been
applied. Firefox was not downloaded; Zen remains a reference checkout.

These are development snapshots, not a selected distribution release baseline.
The Brave checkout began shallow; its history was deepened enough to find the
release commit required by Chromium's build-timestamp generator. Do not change
revisions implicitly while updating dependencies.

## Linux container build

The documented builds ran on openSUSE Tumbleweed hosts; the first had 32 CPUs,
approximately 30 GiB RAM and ample disk. Chromium's supported Ubuntu build environment is provided by a local
rootless Podman image; host packages and existing browser profiles are untouched.

After source/dependency bootstrap, build the image and component browser:

```sh
python3 build/linux/build-browser.py --build-image
```

The image includes Ubuntu 24.04 build dependencies and Node 26/pnpm 11.29.0. The
build uses Brave's scripts, Chromium's pinned Debian sysroot, Clang/Rust and Siso.
It produces `brave/src/out/frankenbrowser/`. Default concurrency is six jobs;
`--jobs N` sets Siso's local limit explicitly. This matters because this Brave
revision only forwards its Ninja jobs option when remote execution is enabled.
Remote execution is disabled in the helper.

For the browser and focused test binaries in the same output directory:

```sh
python3 build/linux/build-browser.py --jobs 6 \
  --target brave,workspace_browser_tests,workspace_container_tests,workspace_service_tests
python3 scripts/test-browser-workspaces.py
```

Alternatively, `python3 build/linux/build-browser.py --verify` builds the browser
and focused suites, then runs those suites automatically. The first complete
component build and focused suites passed on 2026-11-13. Build logs stay in the
ignored `artifacts/` directory of the workspace that ran the build.

Tests run as the current user in the same Ubuntu image. Native browser tests use
Xvfb with a separate test profile, a local embedded web server and one test per
process. Podman's init process lets Xvfb's readiness signal reach its wrapper.
The helper does not disable the browser sandbox. JSON launcher summaries are
written under `artifacts/tests/frankenbrowser/` for the default build directory.

This component build keeps symbols at level 1 and disables optional AI Chat,
Wallet, Rewards, News and Playlist features to reduce development build cost,
plus Brave-server features that reject builds without Brave's private key: Tor,
PSST, the usage ping and local AI models.
Use `--full-brave-features` for a build with upstream product defaults. Every
build sets `updater_prod_endpoint` to Chromium's public updater, because Brave's
server rejects builds without Brave's private service key. Component
builds are for development; benchmark a comparable optimized configuration before
making any performance claim against Zen.

Production RPM builds default to `Release`, with browser PGO, V8 builtins PGO
and ThinLTO enabled. Use
`python3 build/linux/build-rpm.py --jobs 24 --rpm-release <release>` for that pipeline; see [RPM publishing](rpm-publishing.md) for validation and
memory requirements. Direct `build-browser.py --configuration Release` builds
use `out/frankenbrowser-release` by default. Profiles come from the locked source
revisions and are cached without deleting older downloads. A new optimization
configuration needs a broad rebuild; subsequent builds can reuse its outputs.

Do not run two builds against the same output directory concurrently. Retain
completed downloads and build outputs when resuming a failed or interrupted build.
No cache deletion is required by these helpers.

The build helper records whether each output directory is ready under
`artifacts/builds/`. The development launcher refuses to start an incomplete or
failed default build: resource packs and shared libraries can change before the
executable links. Finish a full browser build successfully before launching;
an object-only preflight does not make the browser ready. Installed RPMs use
their own completed files and are unaffected by this development guard.

## Launch

Once the browser has linked successfully:

```sh
python3 scripts/run-frankenbrowser.py
python3 scripts/run-frankenbrowser.py --profile workspaces-test
python3 scripts/run-frankenbrowser.py --user-data-dir /path/to/frankenbrowser-data
python3 scripts/run-frankenbrowser.py --print-user-data-dir
```

The launcher enables `FrankenbrowserWorkspaces`. Its normal user data directory is
`$XDG_CONFIG_HOME/frankenbrowser`, or `~/.config/frankenbrowser` when that variable
is unset or not absolute. The stable RPM has the same default. This directory is
separate from upstream Brave; a default development binary launched directly can
have a channel suffix, while the launcher explicitly selects the normal directory.
Chromium keeps its cache under the corresponding XDG cache directory when the
profile lives under the XDG configuration directory.

Use `--user-data-dir` before `--` to choose another data directory. Use `--profile`
for a named test directory under this checkout's `profiles/`, preserving the old
test locations. These options cannot be combined. `--print-user-data-dir` reports
the selected location without creating it or opening the browser.

Additional browser arguments follow `--`. The initial workspace
is Home. Open the native workspace button to create Work, switch, rename or delete.
The executable is named `frankenbrowser`; the interface still carries upstream
Brave branding at this stage.

For the Essentials feature, use a fresh test profile initially:

```sh
python3 scripts/run-frankenbrowser.py --profile essentials-test
```

Enable vertical tabs, open a website and right-click its tab → **Add to Essentials**.
Saved tiles appear above the ordinary tabs. Right-click a tile to edit, reset,
unload, reorder or remove it. See [Essentials](essentials.md), including the
workspace preference version change and downgrade considerations.

For a first manual check, run this from the project root:

```sh
python3 scripts/run-frankenbrowser.py --profile workspaces-test
```

The Python script is a source-checkout helper. An installed RPM instead provides
the application-menu entry and `frankenbrowser` command; its shell wrapper starts
the native executable with workspaces enabled. See [RPM packaging](rpm-publishing.md).

1. Hover over the workspace icon at the left of the horizontal tab strip; its
   tooltip says Workspaces. With vertical tabs, use the workspace toolbar button.
2. In Home, open a few tabs and sign into a site. Create Work from the workspace
   menu; creation selects it automatically. Open the same site there and verify
   it has a separate login. New tabs should use Work automatically.
3. Switch between Home and Work. Only the selected workspace's tabs should be
   visible, and each workspace should retain its page state and login.
4. Rename Work using its row's edit control. Its tabs and login should remain.
   Quit and relaunch with the same `--profile workspaces-test` argument to check
   that both workspace identities and their logins persist.
5. Delete the disposable Work workspace. Its tabs should close and its site
   storage should be erased. Creating another Work should start with fresh site
   storage, even though the name is the same.

With vertical tabs enabled, workspace buttons sit at the bottom of the tab bar.
The highlighted button is the current workspace. Click another button to switch;
hover an icon to see its full name and Ctrl+number shortcut. Scroll the row if it
overflows, including in a collapsed sidebar. Use the top toolbar's workspace
button for workspace management. Creating a workspace offers an icon picker;
to change an existing name or icon, open its three-dot menu → **Edit workspace**.
The selected icon is saved across restarts. Names remain visible in the management
popup, and changing an icon preserves the workspace's tabs, container and logins.

Press **Ctrl+Shift+C** to copy the current tab's full URL, including query
parameters and fragment, without moving focus. This matches Zen's shortcut and
replaces the DevTools element-inspector binding on Linux and Windows. Use **F12**
or **Ctrl+Shift+I** to open DevTools, then select its element picker if needed.
The shortcut also works in private windows and after switching workspaces.

The application menu's **Settings** entry opens a new Settings tab in the
current workspace on every click. Existing Settings tabs can remain open;
they edit the same browser preferences.

Press Ctrl+1 through Ctrl+9 to select the first through ninth ready workspace.
These shortcuts replace numbered tab selection while isolated workspaces are
enabled. If that workspace position does not exist, nothing changes. Ctrl+9
selects the ninth workspace, even when there are more than nine.

To reorder, open the workspace popup from the toolbar's workspace button, open a
workspace row's three-dot menu, and choose Move earlier or Move later. The menu,
bottom switcher and shortcuts all use that saved order. Reordering and renaming
keep the workspace's tabs and login identity. Relaunch with the same profile to
verify that the order persists.

This profile lives at `profiles/workspaces-test/`, separate from installed Brave
and Zen profiles. Normal launches now use `~/.config/frankenbrowser` by default;
existing checkout profiles are not moved automatically. Tab
restoration also follows the browser's normal startup setting; choose Continue
where you left off if you want every open tab restored on launch. History,
bookmarks, saved passwords and extensions currently belong to the shared profile.

Chrome Web Store extensions can be installed normally. In builds without private
Brave service credentials, extension downloads and updates go directly to
Google's public service, with normal CRX signatures and installation permission
checks. This avoids the authentication error from Brave's private extension
proxy. Extension popups use profile-owned storage and can load in every workspace;
an installed extension and its own login are shared across workspaces.

To retain the workspaces, extensions and logins from the existing test profile
when moving to the normal data directory, quit Frankenbrowser completely first.
Copy the entire user data directory, including `Local State` and `Default`, into
a new destination. Never copy a running profile or merge two existing profiles.
For the default location, from this checkout, when the destination does not exist:

```sh
mkdir -p ~/.config
test ! -e ~/.config/frankenbrowser &&
  cp -aT --no-clobber profiles/workspaces-test ~/.config/frankenbrowser
python3 scripts/run-frankenbrowser.py
```

The original `profiles/workspaces-test/` remains intact. With a custom
`XDG_CONFIG_HOME`, substitute its `frankenbrowser` directory above. Continue
using `--profile workspaces-test` to open the original copy explicitly. Do not
point Frankenbrowser at upstream Brave's live user data directory.

## Smaller checks

The production policy is testable before any Chromium build:

```sh
python3 scripts/test-workspaces.py
python3 scripts/test-workspaces.py --compiler clang++ --sanitize
```

An independent Chromium service test build is also available:

```sh
python3 build/linux/run-workspace-tests.py --suite service
```

Its output is `out/franken-workspace-tests`; `--suite containers` or `all` also
pulls in the container service's larger dependency graph. Prefer the shared
component output when already building the browser.

## Bootstrap notes

The host's npm/node wrappers inherit Orca's `APPIMAGE`/`APPDIR` variables, which
break child invocations. The system corepack wrapper also points to a missing
`corepack-default`, and Brave 1.102.48's `init`/`sync` scripts need Node 26 and
pnpm 11.28.11 or newer. Run them from npm's cache (use `run sync` the same way
for later syncs):

```sh
env -u APPIMAGE -u APPDIR npm exec --yes --package=node@26 --package=pnpm@11 -- \
  pnpm --dir brave/src/brave run init
```

The Chromium clone includes substantial history. Transitive DEPS were resumed
with low concurrency and `--no-history` after server throttling. Brave's sync
then applied patches and fetched toolchains. Use the matching checked-out build
scripts when reproducing this environment, and inspect an existing failed sync
before starting another one.

The generated `build/util/LASTCHANGE.committime` must contain a real release
commit timestamp, not zero; otherwise GN can produce a negative build timestamp
which breaks DevTools generation. Deepening Brave history and rerunning its
`lastchange.py` invocation resolved that during bootstrap.

## Upstream references

- [Brave Core README](https://github.com/brave/brave-core/blob/master/README.md)
- [Brave Linux environment](https://github.com/brave/brave-browser/wiki/Linux-Development-Environment)
- [Brave build configuration](https://github.com/brave/brave-browser/wiki/Build-configuration)
- [Zen build guide](https://docs.zen-browser.app/contribute/desktop/building)

Local build files take precedence over examples for other revisions. A root-only
clone is not a complete browser source bundle: fetch the pinned repositories and
matching engine dependencies, then apply the implementation commits in order.
