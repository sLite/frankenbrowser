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

Several maintainers work in their own workspaces. Resolve the project root from
the checkout you are working in; absolute paths such as `/home/<user>/...` in
docs or automation files describe one installation, not yours. `brave/`, `zen/`,
`profiles/`, `artifacts/` and `publish.env` are ignored and local to each
workspace: paths to logs or evidence under `artifacts/` name files from the
workspace that produced them, and a missing one is not a fault in yours. The
"canonical project" in the operational docs is a workspace's main checkout, as
opposed to a maintenance worktree; the scheduled upgrade job's is configured in
`automation/weekly-brave-upgrade.json`.

Reproducing the current build does not require an upstream upgrade or publishing
credentials. Keep existing source changes, downloads, build outputs and browser
profiles when troubleshooting. Read the guide's recovery notes before repeating
initialization or forcing a sync. Report which validation actually ran.
