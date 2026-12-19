# Source layout

The root repository carries the implementation as patches. An ignored Brave
checkout is disposable only after every intended change is exported and verified.

| Path | Contents |
| --- | --- |
| `sources.lock.json` | Brave tag and base commit, Chromium version and commit, implementation tree and ordered patch list |
| `patches/` | Git mail patches for brave-core, including Brave's own Chromium patch files |
| `build/linux/` | Ubuntu build image, browser and RPM helpers, PGO profile preparation and focused test build |
| `scripts/release.py` | Workstation entry point. The sibling `release_*.py` modules handle source preparation, transport, worker execution and validation |
| `artifacts/releases/RUN_ID/` | Local plan, baseline, optional Brave checkout for adaptation, worker inputs and returned artifacts |
| `work/brave/src/` | Chromium and DEPS in a local build. A server job uses `brave/src/` directly under its run directory |
| `brave/src/brave/` in a build | Independent brave-core repository with the ordered patches applied |

Brave initialization populates the Chromium parent checkout and applies its
Chromium changes. Those modifications are expected. The worker compares
Chromium HEAD to the pinned commit and verifies the security-sensitive files.
The brave-core checkout must match `implementation.tree` with no tracked edits.
Git committer metadata can change the replayed commit SHA. The receipt records
both the locked implementation and the actual worker commit.

Zen and Firefox metadata in the lock is historical reference material. Neither
source tree participates in the build. `publish.env`, profiles and build caches
are excluded from the server input list.

See [patch review](implementation-plan.md) and [local builds](agent-build-guide.md).
