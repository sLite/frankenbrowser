# Source checkouts and build preparation

Inspected on 2026-11-13. Exact commits are recorded in `../sources.lock.json`.

| Checkout | Upstream | Purpose |
| --- | --- | --- |
| `zen/` | https://github.com/zen-browser/desktop | Zen interface, Firefox patches, preferences, tests, assets |
| `brave/src/brave/` | https://github.com/brave/brave-core | Brave implementation, Chromium patches, build orchestration |

Both were cloned using `git clone --depth 1`. This includes tracked source at
HEAD, not full history. Use targeted fetches when history becomes necessary.
`brave/brave-browser` is the issues/releases/wiki repository; Brave's actual
implementation is in `brave-core`, so a duplicate checkout is unnecessary.

The inspected revisions specify Brave 1.102.8 / Chromium 158.0.8127.37 and
Zen's Firefox dependency 160.0. These are development snapshots, not a claim
that the default branches are stable releases. Select and test a suitable
release baseline before distribution, updating the lock deliberately.

## What has and has not been fetched

Present: both product source repositories, including Brave's vendored tracked
files. Both working trees were clean after cloning.

Not yet present: Chromium itself and its transitive DEPS checkouts, depot_tools,
build toolchain downloads, npm/pnpm dependencies, Zen's generated Firefox tree,
or compiled binaries. Fetch the engine through the matching Brave bootstrap;
do not clone an unrelated latest Chromium next to it. Full dependency sync and
compilation belong to milestone 1, rather than the architecture inspection.

## Host observations

- openSUSE Tumbleweed, x86 Linux environment; verify target architecture at bootstrap.
- Approximately 1.3 TiB free disk space at inspection.
- Approximately 30 GiB RAM total, 5.9 GiB available at inspection; swap already in use.
- Node 24.22.1, npm 11.19.1, Git 2.56.0; Python, clang and ninja on PATH.
- pnpm absent from PATH; Docker and Podman commands available, execution not tested.

The checked-out Brave package requires Node >=24.16.0 and <27 and pnpm >=11.11.0.
Node meets that constraint. Provision a compatible pnpm version and record its
exact version for reproducibility. The public Linux guide's dependency script
is Debian/Ubuntu-oriented. Prefer a documented supported Linux container build
environment on this host, with a persistent source/output volume and correct
UID ownership; first verify runtime permissions and GUI/GPU access. Alternatively,
map dependencies explicitly to openSUSE. Do not run apt commands on the host.

Budget several hundred GB for Chromium, dependencies and build output; measure
actual use. Start compilation with low concurrency given current available RAM;
choose the concrete jobs flag from the checked-out build tool's help. A release
link may need more memory than a component build. Do not infer feasibility from
swap capacity alone.

## Next build sequence (not executed)

After providing pnpm and the supported build environment:

```sh
cd brave/src/brave
git switch -c frankenbrowser
pnpm run init
pnpm run build
```

`init` installs locked dependencies and syncs Chromium/DEPS through Brave's
scripts. Record resulting engine revisions, toolchain versions and GN arguments.
Check that bootstrap preserves the selected Brave revision. Build unmodified
Brave first; then launch with an explicitly separate development profile using
the arguments supported by `pnpm start --help`. Keep the sandbox enabled.

For benchmark comparisons, build a comparable optimized configuration after the
component build works. Do not compare a debug/component fork with release Zen
and call that an engine benchmark.

A Zen build is optional for behavior archaeology. `zen/package.json` uses
`npm run init` to fetch/import/bootstrap Firefox and `npm run build` to compile.
A released Zen binary can supply initial interaction references more cheaply.

## Reproducing the inspected product sources

Clone the URLs into the paths above and fetch/checkout the exact SHA from
`sources.lock.json`. A new shallow clone of the default branch alone does not
reproduce today's checkout. Engine versions are references only until their
bootstrap has resolved and recorded the transitive dependencies.

## Upstream instructions

- [Brave Core README](https://github.com/brave/brave-core/blob/master/README.md)
- [Brave Linux environment](https://github.com/brave/brave-browser/wiki/Linux-Development-Environment)
- [Brave build configuration](https://github.com/brave/brave-browser/wiki/Build-configuration)
- [Zen build guide](https://docs.zen-browser.app/contribute/desktop/building)

Local build files take precedence over potentially stale examples in web docs.
