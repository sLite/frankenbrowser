# Source checkouts and build preparation

Pinned source revisions are in `sources.lock.json`. The independent checkouts
are ignored by the project repository; exported Brave commits are in `patches/`.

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

The host is openSUSE Tumbleweed with 32 CPUs, approximately 30 GiB RAM and ample
disk. Chromium's supported Ubuntu build environment is provided by a local
rootless Podman image; host packages and existing browser profiles are untouched.

After source/dependency bootstrap, build the image and component browser:

```sh
python3 build/linux/build-browser.py --build-image
```

The image includes Ubuntu 24.04 build dependencies and Node 24/pnpm 11.11.0. The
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
and focused suites, then runs those suites automatically. The active first build
has a continuation waiting to regenerate the final graph and run this verification;
its combined log is `artifacts/workspace-verification-pipeline.log`.

Tests run as the current user in the same Ubuntu image. Native browser tests use
Xvfb with a separate test profile, a local embedded web server and one test per
process. The helper does not disable the browser sandbox. JSON launcher summaries
are written under `artifacts/`.

This component build keeps symbols at level 1 and disables optional AI Chat,
Wallet, Rewards, News and Playlist features to reduce development build cost.
Use `--full-brave-features` for a build with upstream product defaults. Component
builds are for development; benchmark a comparable optimized configuration before
making any performance claim against Zen.

Do not run two builds against the same output directory concurrently. Retain
completed downloads and build outputs when resuming a failed or interrupted build.
No cache deletion is required by these helpers.

## Launch

Once the browser has linked successfully:

```sh
python3 scripts/run-frankenbrowser.py
python3 scripts/run-frankenbrowser.py --profile workspaces-test
```

The launcher enables `FrankenbrowserWorkspaces` and uses only the named directory
under `profiles/`. Additional browser arguments follow `--`. The initial workspace
is Home. Open the native workspace button to create Work, switch, rename or delete.
The executable is named `frankenbrowser`; the interface still carries upstream
Brave branding at this stage.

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
`corepack-default`. Initial dependency setup used:

```sh
env -u APPIMAGE -u APPDIR npm exec --yes --package=pnpm@11.11.0 -- \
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
