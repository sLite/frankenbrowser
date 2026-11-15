# Upgrade history

## 2026-11-15: brave-core master 3a1441b, squashed patch series

- Upstream: brave-core `87ae149` (master, 2026-11-13) to `3a1441b` (master,
  2026-11-15), 19 commits. Brave 1.102.8 and Chromium 158.0.8127.37
  (`b8c2be8`) are unchanged. The latest stable release, v1.99.57 on Chromium
  157, is older than this base, so the stable-only policy reported
  `AHEAD_OF_STABLE`; this upgrade follows the nightly line deliberately.
- Patches: the 35 incremental patches were squashed into 4 logical patches in
  `patches/`, each of our files written once. On the old
  base the squashed series reproduced the 35-patch tree exactly
  (`033c5cb`) before it was rebased.
- Compatibility: the rebase applied without conflicts. Upstream's plaster
  `add_include` format change does not affect our rewrite definitions, and the
  removal of `BraveBrowserViewLayout` left our tabbed layout change intact.
  Brave's sync needs pnpm 11; pnpm 10 rejects its `--yes` option.
- Validation: policy suites (18, plain and sanitized), component build, and
  focused suites with 20 service, 72 container and 51 browser tests passed.
  The exported series reproduces the tested tree (`42c927e`).
- Implementation: `cba36f3`. The previous 35-patch series remains in the root
  repository's history.
- No user-visible changes.
