# Upgrade history

## 2026-11-29: Brave nightly v1.102.48, Chromium 159

- Upstream: brave-core `3a1441b` (master) to the v1.102.48 nightly tag commit
  `68f2e67`, 610 commits. Brave 1.102.8 to 1.102.48; Chromium 158.0.8127.37 to
  159.0.8154.34 (`4deb883`), a new milestone. Upgraded in place on the nightly
  line, per the maintainer preferences now recorded in the runbook.
- Patches: the 9-patch series stays at 9; every fix is folded into the patch
  that owns the file.
- Compatibility:
  - Packaging: Brave's regenerated RPM script patch again omits the
    `brave-keyring` dependency.
  - Keyless services: upstream enables the Shields element picker on iOS too;
    it stays off only in builds without a Brave services key.
  - Workspaces: Brave moved the tab layout helper and tab search hooks from
    `#define` overrides to plaster rules. The workspace tab filtering
    (`FillWorkspaceInfo`, now returning `void`) and the tab search filters were
    ported to those rules, and upstream's new `log_metrics` constructor
    parameter was added. Chromium 159 replaced `MdTextButton`'s color-id
    overrides with `ColorVariant` overrides; the Essentials tiles and Brave's
    button override were ported.
  - Generated Chromium patches were regenerated with `plaster.py apply --all`.
  - Brave's sync now requires Node 26 and pnpm 11.28.11 or newer; the build
    image uses Node 26 and pnpm 11.29.0.
- Validation: policy suites (18, plain and sanitized), component build, and
  focused suites with 20 service, 72 container and 63 browser tests (70 runs)
  passed. The exported series reproduces the tested tree (`bba8014`).
- Implementation: `12ad8dd`.
- Package: production RPM 1.102.48-1 passed the focused suites in Release mode
  (20 service, 72 container, 62 browser tests), installed with its
  dependencies in a fresh openSUSE Tumbleweed container and started sandboxed
  as an unprivileged user, then was published to the `daniel` registry.
- No user-visible changes beyond the upstream Brave and Chromium update.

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
