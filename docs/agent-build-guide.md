# Reconstructing and building Frankenbrowser with an AI agent

This is a procedure for an agent working from a clone of the root repository,
without the original maintainer's `brave/`, `zen/`, downloads or build outputs.
Carry out the steps, inspect their results, and resolve failures before moving
on. Existing build helpers handle compilation and tests; no new bootstrap script
is needed.

The documented target is Linux desktop using rootless Podman. Windows, macOS and
other architectures have not been validated by this project. Zen is only an
interface reference and is unnecessary for building Frankenbrowser.

## 1. Establish the inputs and environment

Read `sources.lock.json`, `build/linux/Containerfile`,
`build/linux/build-browser.py` and `docs/source-checkouts.md`. The lock provides:

- `repositories[name=brave-core]`: upstream URL, checkout path and base revision.
- `implementation.patches`: the complete implementation series, in apply order.
- `engine_dependencies.chromium`: expected Chromium version and Git revision.
- `implementation.revision`: the Brave commit in the workspace that recorded the
  lock. It cannot be fetched from upstream, and applying the patches elsewhere
  gives different commit IDs (see section 3).
- `implementation.tree`: the Git tree ID of that commit. Applying the patches to
  the locked base gives this exact tree in every workspace, so use it to verify.

Use the lock from the root commit being built. Do not substitute today's Brave
or Chromium, or fetch the implementation revision from upstream Brave. This is
a reconstruction of a pinned fork; upstream upgrades are a separate workflow.

From the root of the clone, keep an absolute path for commands below:

```sh
export FRANKEN_ROOT="$PWD"
```

Check available disk, RAM, CPU, Python 3, Git, Node, pnpm and rootless Podman.
Allow substantial space for Chromium, transitive dependencies, toolchains and
outputs, and substantial download/build time. The original build used roughly
30 GiB RAM; that is a reference machine, not a measured minimum. Start with six
compile jobs or fewer on a smaller machine. Check free space during setup.

Bootstrap runs on the host before the Ubuntu build image exists. Provide host
Git, Python 3, Node and pnpm plus the Linux prerequisites required by the pinned
Brave checkout. Read its README and `package.json` after fetching it. At the
currently locked revision (Brave 1.102.48), the checkout's `devEngines` require
Node `>=26.13.1 <27.0.0` and pnpm `>=11.28.11`; Node 26.13.1 and pnpm 11.29.0
were used. The container does not install these tools on the host.

Check `podman info` and that rootless containers run as the current user. Do not
run the whole checkout or browser as root. Host package installation depends on
the recipient's distribution; the original openSUSE host is not required.

If continuing an existing checkout, inspect Git status in the root, Brave and
Chromium repositories and check for active sync/build processes first. Reuse
completed steps rather than overwriting source trees or launching duplicates.

## 2. Fetch Brave at the locked base

Create the checkout at `brave/src/brave`, using the URL from the lock. For a new
checkout, the current layout can be created with:

```sh
mkdir -p "$FRANKEN_ROOT/brave/src"
git clone https://github.com/brave/brave-core.git "$FRANKEN_ROOT/brave/src/brave"
```

Read the base SHA from `repositories[name=brave-core].revision` and create the
local implementation branch at that exact SHA:

```sh
git -C "$FRANKEN_ROOT/brave/src/brave" checkout -b frankenbrowser <locked-base-sha>
```

Replace angle-bracket placeholders with actual values before executing commands.
Verify `git rev-parse HEAD` equals the locked base and the checkout is clean.
A full Brave clone is intentional: its release timestamp hook needs history.
A shallow clone is possible, but may need deepening as described below.

Do not clone the separate `brave-browser` issue/release repository as the source
base. Do not clone Chromium on top of `brave/src` manually: Brave initialization
knows how to populate the parent checkout around the nested Brave repository.

## 3. Apply the Frankenbrowser commits

In the root repository, check that every path in `implementation.patches` exists.
Apply exactly those files in the listed order with `git am`, using absolute
paths. The invocation has this form:

```sh
git -C "$FRANKEN_ROOT/brave/src/brave" am \
  "$FRANKEN_ROOT/patches/0001-Add-Linux-packaging-branding-and-launcher-for-Frankenbrowser.patch" \
  <remaining-patch-paths-in-lock-order>
```

Supply the complete list; this example is not a command to apply only patch 1.
The current filenames are numbered in apply order, so `patches/*.patch` is also
usable after checking that its expansion matches the lock exactly, with no extra
patch files. If Git needs a committer identity, use the recipient's identity or
a clearly identified local build identity configured only in the Brave repo.

These are Frankenbrowser patches to **brave-core**. Brave also maintains its
own Chromium patches inside that checkout; dependency initialization applies
those separately. Do not apply the root `patches/` to Chromium directly.

Confirm the resulting branch contains one commit per listed patch above the
locked base and has no incomplete `git am` operation or unintended local edits.
Then verify the source:

```sh
git -C "$FRANKEN_ROOT/brave/src/brave" rev-parse HEAD^{tree}
```

The output must equal `implementation.tree`. Commit IDs will differ from
`implementation.revision`, because `git am` records you as committer with the
current time; that alone is not a reproduction failure. Do not change the lock
to match locally created commit IDs.

To update an existing checkout to a newer lock, for example after the patch
series was replaced, keep the old branch under a tag and rebuild it:

```sh
cd "$FRANKEN_ROOT/brave/src/brave"
git tag <backup-tag> frankenbrowser
git fetch origin <locked-base-sha>
git checkout -B frankenbrowser <locked-base-sha>
git am <patch-paths-in-lock-order>
```

Before doing this, export any local commits that are not yet in the root
repository's patches; reapply them afterwards from the tag. Verify the tree as
above, then continue with the sync in section 4, since the base can bring other
Brave dependencies and Chromium patches.

If a patch fails, first check the base revision, checkout path, prior applied
patches and local modifications. A locked reconstruction should not require
rebasing onto another upstream version. Preserve and report any real conflict.

The small production policy suite can now run, before downloading Chromium,
if a host C++20 compiler is available:

```sh
cd "$FRANKEN_ROOT"
python3 scripts/test-workspaces.py
```

## 4. Initialize Chromium and dependencies

Read the pinned Brave README, `package.json` and
`build/commands/scripts/sync.ts` before initialization. Check that the Chromium
version in `package.json` agrees with the root lock. From the project root:

```sh
cd "$FRANKEN_ROOT"
env -u APPIMAGE -u APPDIR pnpm --dir brave/src/brave run init
```

This installs the frozen JS dependencies and runs Brave's initialization:
Chromium, transitive DEPS, depot_tools, Brave dependencies, upstream patches and
toolchain hooks. It is a large operation; retain logs and inspect the exit code.
Clearing `APPIMAGE`/`APPDIR` avoids inherited application wrapper interference.
If the host Node or pnpm does not satisfy those ranges, or its launcher is
broken, run matching versions from npm's cache without installing them system
wide:

```sh
env -u APPIMAGE -u APPDIR npm exec --yes --package=node@26 --package=pnpm@11 -- \
  pnpm --dir brave/src/brave run init
```

After successful initialization, check `git -C brave/src rev-parse HEAD` against
`engine_dependencies.chromium.revision`, and check that the Brave branch still
contains the complete implementation series. Chromium files modified by Brave's
patch application are expected; do not reset them to make status clean. Check
that hooks completed and pinned compilers/sysroots were downloaded.

On a partial failure, diagnose the failing phase and resume it. The normal
post-initialization entry point is `pnpm --dir brave/src/brave run sync`, with
the same environment cleanup. Inspect the pinned sync options before using
them. Initializing with `--init` enables forced dependency synchronization, so
do not repeatedly initialize an existing working tree as a generic repair.
If throttled, inspect the pinned gclient wrapper and use reduced concurrency
and, when appropriate, `--no-history` for dependency downloads. Do not delete
the entire checkout or caches, force-reset changes, skip failed hooks, or change
the locked revisions to work around a download failure.

Check `brave/src/build/util/LASTCHANGE.committime` contains a positive release
commit timestamp. If a shallow Brave clone yields zero or a negative generated
build timestamp, deepen Brave's upstream history until a numeric version commit
is available. Inspect the `brave_lastchange` hook in `brave/src/brave/DEPS` and
rerun its exact action from `brave/src/brave` (or rerun the relevant hooks).
Do not write an arbitrary timestamp. The original checkout needed 200 additional
Brave commits; the amount required can differ.

## 5. Build and run the focused suites

Once bootstrap and hooks have completed, run from the root:

```sh
cd "$FRANKEN_ROOT"
python3 build/linux/build-browser.py --build-image --jobs 6 --verify
```

The helper creates the Ubuntu 24.04 image with Chromium build dependencies,
Node and pnpm, then builds the component browser and the workspace browser,
container and service test executables. `--verify` runs those suites in the
container, using Xvfb for browser tests. Output is in
`brave/src/out/frankenbrowser`; test summaries are under
`artifacts/tests/frankenbrowser/`. The image build needs
`brave/src/build/install-build-deps.py`, so it cannot replace source bootstrap.

Wait for completion and inspect the result. To resume an interrupted build,
reuse the same command and output directory; omit `--build-image` if the image
already exists and has not changed. Lower `--jobs` if memory is exhausted.
Never run concurrent builds against the same output directory or the shared
named build container. Do not bypass the launcher's incomplete-build guard.

See `docs/source-checkouts.md` for feature flags and smaller test targets.
The default component build disables several optional Brave features to reduce
cost; `--full-brave-features` selects upstream feature defaults. Component builds
are development outputs, not optimized performance benchmarks.

## 6. Launch and inspect the browser

On the Linux graphical host, from the root:

```sh
python3 scripts/run-frankenbrowser.py --profile first-build-check
```

This enables workspaces and creates a separate test profile inside the checkout.
Check workspace creation, switching, independent site logins, rename, deletion
and persistence after restart. Enable vertical tabs to inspect the bottom
workspace switcher and workspace-local Essentials. Follow the fuller manual
checks in `docs/source-checkouts.md` and `docs/essentials.md`.

If host shared libraries are missing, diagnose the loader output and install
the appropriate runtime dependencies for that distribution. The build container
supplies build dependencies, not the graphical host's runtime environment.
Retain the browser sandbox. Use a disposable test profile, never an existing
Brave or Zen profile. A normal launch without `--profile` uses the recipient's
XDG Frankenbrowser data directory.

## 7. Changing the fork and updating the lock

Commit changes on the `frankenbrowser` branch in `brave/src/brave`. Then, from
the root:

1. Export the series relative to the locked base, replacing the previous files:
   `git -C brave/src/brave format-patch <locked-base-sha>..frankenbrowser -o patches`
   after removing the old `patches/*.patch` files.
2. Update `implementation.patches` to the new filenames in order,
   `implementation.revision` to `git -C brave/src/brave rev-parse HEAD` and
   `implementation.tree` to `git -C brave/src/brave rev-parse HEAD^{tree}`.
   Change `repositories[name=brave-core].revision` only when the upstream base
   itself changes; it is never the implementation commit.
3. Check that the exported files reproduce the tree without touching the
   checkout: with `GIT_INDEX_FILE` set to a temporary file, run `git read-tree
   <locked-base-sha>`, `git apply --cached` each listed patch in order, and compare
   `git write-tree` with `implementation.tree`.

Update the documentation for user-visible changes and run the checks that cover
the change before committing the root repository.

## Optional references and packaging

For Zen interface work, fetch `repositories[name=zen]` at its locked revision
into `zen/`. Firefox and a Zen build are unnecessary for the Brave-based browser.

For a local RPM, follow `docs/rpm-publishing.md` and use
`python3 build/linux/build-rpm.py --jobs 6` after the component build completes.
It makes a separate production Release build with PGO and ThinLTO and validates
the focused suites. Pinned browser and V8 profiles are downloaded automatically;
older downloaded profiles and existing build outputs are retained.
Registry publishing, weekly upgrade automation and the original maintainer's
`publish.env` are unnecessary for building or using the browser. Any absolute
maintainer paths in those operational documents refer to that installation;
use this clone's actual location for local work.

When handing the build back, report the root revision, locked upstream
revisions, applied patch count, resulting tree ID, configuration, output path,
test results and
manual checks actually performed. Distinguish successful patch reconstruction
from a complete dependency sync, successful compilation and a tested launch.
