# Working on Frankenbrowser

For a fresh clone, follow [the agent build guide](docs/agent-build-guide.md).
It explains how to reconstruct the browser from this repository alone: fetch
the locked upstream sources, apply the exported implementation patches, sync
dependencies, build, test and launch. Zen is an optional reference, not a build
dependency.

Treat `sources.lock.json` as the source of truth for revisions and patch order.
Verify a Brave checkout by its tree ID (`git rev-parse HEAD^{tree}` must equal
`implementation.tree`); commit IDs differ between workspaces that apply the same
patches. To change the fork and update the lock, follow section 7 of the guide.
The `brave/` and `zen/` directories are separate, ignored repositories; root Git
commits do not capture changes inside them. Preserve implementation changes as
exported patches and update the lock when intentionally changing the fork.

The project is maintained by Daniel Selinger in a self-hosted Gitea repository,
`ssh://git@git.apps.local.slite.org:22222/daniel/frankenbrowser.git`
(<https://git.apps.local.slite.org/daniel/frankenbrowser>). It started as a joint
project with Armin Walland, whose GitHub repository it no longer pushes to.
Commit and push only when asked. RPMs are published to the `daniel` package
registry on that Gitea; see `docs/rpm-publishing.md`.

The "canonical project" in the operational docs is the main checkout,
`/home/daniel/git/frankenbrowser`, as opposed to a maintenance worktree. Resolve
paths from the checkout you are working in. `brave/`, `zen/`, `profiles/`,
`artifacts/` and `publish.env` are ignored and local; evidence paths under
`artifacts/` from the joint period may name files that only existed on the other
maintainer's machine, so a missing one is not a fault here.

Reproducing the current build does not require an upstream upgrade or publishing
credentials. Keep existing source changes, downloads, build outputs and browser
profiles when troubleshooting. Read the guide's recovery notes before repeating
initialization or forcing a sync. Report which validation actually ran.
