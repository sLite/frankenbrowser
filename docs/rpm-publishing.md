# RPM distribution

## Workstation credentials

Use `publish.env.example` to create the ignored `publish.env` only if it is
absent. Keep it owner-only (0600). Set `GITEA_BASE_URL` to
`https://git.apps.local.slite.org`, username and package owner to `daniel`,
and `GITEA_TOKEN` to a token with package read and write access. Never copy
the file to a build workspace or include the token in arguments or logs.

```sh
python3 scripts/publish-rpm.py --check
```

This checks registry read access. Write access is exercised on upload.

## Verification and publication

Use `python3 scripts/release.py --promote --publish` for an upgrade or
`python3 scripts/release.py --resume RUN_ID --publish` to publish a verified
run later. For a different fork build at the same version, use `--locked`
and increment `--rpm-release` above the latest published release.

The worker records both policy runs, component and Release suite summaries,
restart stages, skips and log hashes. The workstation fetches the RPM and
`build-configuration.json`, checks digests, package identity, layout, sandbox
mode, dependencies and scriptlets, and generates `result/validation.json`.
The publisher verifies the exact RPM SHA-256, source revisions, release number,
non-component configuration, ThinLTO and browser and V8 PGO settings.
No installation or standalone browser launch is performed.

To verify a saved receipt without network access, set `RPM` to the exact file
in that run's result directory.

```sh
RUN="$PWD/artifacts/releases/RUN_ID"
python3 scripts/publish-rpm.py "$RPM" --source-lock "$RUN/work/sources.lock.json" \
  --validation-report "$RUN/result/validation.json" --verify-only
```

The publisher checks Gitea for an existing package first. It accepts identical
content after registry re-signing, rejects conflicts, and downloads the remote
artifact to verify a new upload. `result/publication.json` records success.
After an ambiguous upload inspect the run before explicitly resuming. Never
delete a published version to reuse its identity.

## Install on openSUSE

Add the repository once and review its signing key when prompted.

```sh
sudo zypper addrepo https://git.apps.local.slite.org/api/packages/daniel/rpm.repo
sudo zypper refresh
zypper search -s frankenbrowser
```

Nightly 1.102.48-1 sorts above Stable 1.101.67-1. Close the browser and back
up the profile before switching. To select this specific Stable build use

```sh
sudo zypper install --oldpackage 'frankenbrowser=1.101.67-1'
```

Check the selected version on subsequent updates while a higher Nightly RPM
remains in the repository. The command above does not lock the package.
