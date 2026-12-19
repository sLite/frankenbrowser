# Upgrade history

## 2026-12-19 — Brave Stable 1.101.67 and Chromium 159.0.8154.113

- Switched from Nightly 1.102.48 to Stable tag `v1.101.67` (`a61ae2c`).
  Chromium advanced from 159.0.8154.34 to 159.0.8154.113 (`d525950`).
  The build verified the M159 fix for CVE-2026-155242 before and after compilation.
- Retained all nine patches. Adapted Linux packaging, keyless Shields behavior,
  workspace tab layout and tab search to the Stable sources. The tested
  implementation tree is `aa6ab717b5ed82e694fa403b9baff0755aee3825`.
- Verified component and optimized Release builds. Release passed 20 service
  and 72 container cases and 68 of 69 browser runs including restart stages.
  Semantic tab search was skipped because local AI was disabled.
- Published `frankenbrowser-1.101.67-1.x86_64.rpm` to Gitea and verified its
  remote content. No RPM installation or standalone launch was performed.
  The previous Nightly RPM has a higher version number.
- The RPM helper now generates the missing Ads Internals JS bindings before
  compiling this release. Future upgrades follow Stable and publication uses
  the automated suites without an extra installation or launch.

## Release tooling after the Stable migration

The release controller now prepares patches locally, starts an isolated
server job, and generates validation receipts from recorded results. The
1.101.67-1 release above used the previous manual procedure. Its scripts
and generated files reference the original absolute build path. Treat the
manual build as an archive. The controller only resumes jobs it created.
