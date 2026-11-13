# Frankenbrowser

An experiment to bring Zen Browser's usability and customization to Brave's
Chromium foundation (Blink/V8 plus Brave's browser integrations).

**Status: workspace policy implemented and tested; persistent-state adapter added.
Chromium bootstrap is in progress. No runnable Frankenbrowser UI yet.**

The intended result is Zen's interaction model running on Brave's foundation.
Zen's Firefox-dependent interface cannot be connected directly to Blink; this
requires a browser-interface port, with selective reuse of Zen code and assets.

- [Implementation status](docs/implementation-status.md): code, tests and next integration steps.
- [Implementation plan](docs/implementation-plan.md): architecture, feature mapping, milestones, acceptance criteria.
- [Source and build notes](docs/source-checkouts.md): revisions, prerequisites, next build steps.
- [Source lock](sources.lock.json): exact revisions inspected.

## Product rule

Each workspace owns one isolated container. Work shows only Work tabs; Home
shows only Home tabs. New tabs automatically use the active workspace's
container. Creating a workspace creates its container; editing preserves its
identity; deleting it closes all its tabs and deletes its container/site data.
Pins and Essentials are workspace-local too.

## Source layout

```text
frankenbrowser/              Project repository: plans, source lock, future tooling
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
The corresponding patch is retained in `patches/` so this repository preserves
the implementation as well as the source lock. The root repository alone is
not a complete browser source bundle.

Initial target: Linux desktop on the current machine. Windows/macOS follow once
the core interaction model works. Performance improvements must be measured,
not assumed from changing engines.

## Run workspace policy tests

```sh
python3 scripts/test-workspaces.py
python3 scripts/test-workspaces.py --compiler clang++ --sanitize
```

These compile the actual C++ policy without requiring a Chromium build. Browser
integration and persistence adapter tests require the full Brave toolchain.
