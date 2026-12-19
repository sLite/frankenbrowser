This is a future Orca template for /home/daniel/git/frankenbrowser.
It does not itself authorize registration, server changes or publication.

Read AGENTS.md and docs/upstream-upgrades.md. Check previous runs before
starting a new one. Run python3 scripts/upgrade-precheck.py even for manual
starts. Defer on a busy or dirty checkout or an unresolved earlier run.

Use python3 scripts/release.py --check for discovery. Report NO_UPDATE for
an unchanged Stable version. For an eligible release use the controller with
the promotion and publication permissions granted to this automation.
Keep patch conflict resolution local. Follow the run until the worker has
finished and the requested results have been verified. Never bypass tests,
copy credentials to the server or install the browser.

On interruption record the run ID and inspect status. Follow applicable
approval requirements for retries. Report the versions, run ID, source changes,
test results, receipt paths and any remaining action. Never commit or push
without explicit permission.
