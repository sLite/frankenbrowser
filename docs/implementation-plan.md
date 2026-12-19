# Reviewing a Stable patch port

Use this checklist when a new Stable tag changes an integration point.
Keep the original patch authors and fold compatibility changes into the patch
that owns the behavior.

| Patch | What to check |
| --- | --- |
| 0001 | Native binary, wrapper and symlinks, RPM metadata, icon registration and packaging dependencies |
| 0002 | Keyless Chromium services and Brave feature guards |
| 0003 | Workspace policy, persistence and service tests |
| 0004 | Storage partitions, tab routing, restore, native UI, Essentials, Plaster rules and generated Chromium changes |
| 0005–0006 | Copy URL shortcut and Linux default browser identity |
| 0007 | Optimized builds without private service keys |
| 0008–0009 | Settings navigation and vertical tab Clear action |

## Resolve a replay failure

Work inside `artifacts/releases/RUN_ID/prepare` on the workstation. Inspect
`git status` and `git am --show-current-patch`. Compare the incoming hooks
with Stable. When an override moved to a Plaster rule, port the rule and
check its generated patch against the matching Chromium source. On a
synchronized development copy use Brave's `tools/cr/plaster.py apply --all`
and `tools/cr/plaster.py check` with `vendor/depot_tools` on PATH.

After reviewing the resolution, stage only the intended files and complete the
pending `git am --continue` when authorized. Preserve one commit per patch
in order. Resume the run to export and replay the series. A change in the
number of patches requires an intentional lock update. Never skip a failing
patch to make the series apply.

## Check engine and tooling changes

- Review Chromium storage and navigation APIs against the [workspace contract](implementation-status.md).
- Recheck Node, pnpm and the pinned browser and V8 optimization profiles.
- Stable 1.101.67 needs Ads Internals and Mojo JavaScript bindings before RPM
  compilation. `build-rpm.py` builds them in the same output directory for
  that version. Check the upstream GN dependency on later releases.
- `scripts/release_worker.py` checks the M159 CVE-2026-155242 file hashes.
  If either file changes, compare it and the regression test with Chromium
  commit `b5abc38941a9a85444cafe277cbcde4d80d82c54`. Document why the fix
  still holds before updating expected hashes and starting a new run.
