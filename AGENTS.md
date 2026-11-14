# Working on Frankenbrowser

For a fresh clone, follow [the agent build guide](docs/agent-build-guide.md).
It explains how to reconstruct the browser from this repository alone: fetch
the locked upstream sources, apply the exported implementation patches, sync
dependencies, build, test and launch. Zen is an optional reference, not a build
dependency.

Treat `sources.lock.json` as the source of truth for revisions and patch order.
The `brave/` and `zen/` directories are separate, ignored repositories; root Git
commits do not capture changes inside them. Preserve implementation changes as
exported patches and update the lock when intentionally changing the fork.

Reproducing the current build does not require an upstream upgrade or publishing
credentials. Keep existing source changes, downloads, build outputs and browser
profiles when troubleshooting. Read the guide's recovery notes before repeating
initialization or forcing a sync. Report which validation actually ran.
