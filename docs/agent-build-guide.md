# Local builds and debugging

Run from the root of the workstation checkout. Use Python 3.11+, Git, curl,
RPM tools and rootless Podman with a user runtime directory. The pinned Stable
source requires Node 26.13.1 or later in the 26.x line and pnpm 11.28.11 or
newer. The server uses pnpm 11.29.0. Check `devEngines` on upgrades. The
container supplies the compilation environment. Host Node and pnpm are needed
for Brave initialization before the image can be built.

## Reproduce the pinned release

```sh
python3 scripts/release.py --locked --local --jobs 6
```

Allow space for Chromium, dependencies and two build outputs. The worker runs in
the foreground, builds the Ubuntu image if absent, and runs the same validation
as the server. It never needs the publishing credentials for a debug build.
Use `python3 scripts/release.py --resume RUN_ID` after an interruption.

## Inspect a component build

Set `WORK` to the local workspace printed by the controller. After the component
stage has succeeded, the following commands run individual checks there.
The last command opens a developer browser only when explicitly requested.

```sh
WORK="$PWD/artifacts/releases/RUN_ID/work"
python3 "$WORK/scripts/test-browser-workspaces.py" --suite service
python3 "$WORK/scripts/test-browser-workspaces.py" --suite containers
python3 "$WORK/scripts/test-browser-workspaces.py" --suite browser
python3 "$WORK/scripts/run-frankenbrowser.py" --profile debug
```

Use a separate profile. Without `--profile` the launcher uses the normal
Frankenbrowser profile. Keep the sandbox enabled. The native executable needs
the matching resources and libraries in its output directory.

To iterate on an isolated development checkout with synchronized sources,
run the helpers below from that checkout. Do not edit an active release job.
Changing tested code requires a new release run.

```sh
python3 scripts/test-workspaces.py
python3 scripts/test-workspaces.py --compiler clang++ --sanitize
python3 scripts/test-linux-package-launcher.py
python3 build/linux/build-browser.py --jobs 6 --verify
```

The standalone policy tests require host C++20 compilers. The release worker
uses Chromium's Clang inside Podman. Use `--image-only` on the build helper
to rebuild the image after a toolchain or Containerfile change. Use
`--target` for a narrow compile check. Only a complete build is launchable.

## Offline tooling checks

These tests use temporary directories, local Git fixtures and a mock registry.
They work from a root-only checkout without Chromium.

```sh
for suite in build-browser build-rpm check-stable-release release release-profiles run-frankenbrowser publish-rpm upgrade-precheck
do
  python3 -B "scripts/test-$suite.py" || exit 1
done
```

`python3 scripts/release.py --check` separately checks live upstream metadata.
