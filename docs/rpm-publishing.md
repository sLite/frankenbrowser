# Building and publishing Frankenbrowser RPM packages

Frankenbrowser uses Brave's native Linux RPM pipeline and publishes to the RPM
registry of the `daniel` account on the local Gitea at
`https://git.apps.local.slite.org`. The weekly upgrade job is authorized to build
and publish after validation; the publishing command is also available for
manual runs. It never installs an RPM on the host.

## Install from the registry

```sh
sudo zypper addrepo https://git.apps.local.slite.org/api/packages/daniel/rpm.repo
sudo zypper refresh
sudo zypper install frankenbrowser
```

Gitea signs the repository metadata; zypper asks to trust its key on the first
refresh. Later releases arrive with normal `zypper update`.

## Credentials and destination

Create the git-ignored `publish.env` at the project root from the tracked
example, owner-only, and set its token:

```sh
install -m 600 publish.env.example publish.env
```

```dotenv
GITEA_BASE_URL=https://git.apps.local.slite.org
GITEA_USERNAME=daniel
GITEA_PACKAGE_OWNER=daniel
GITEA_TOKEN=<token with package read and write access>
```

Gitea RPM packages belong to a user or organization, not to a repository, and
they are not Git release attachments. Uploads go to the owner's registry,
`PUT https://git.apps.local.slite.org/api/packages/daniel/rpm/upload`, which the
publisher derives from the base URL and owner. Optional `GITEA_RPM_GROUP` selects
a subgroup such as `opensuse/tumbleweed`; omission uses the owner's default RPM
repository. Publishing requires package write permission; the read-only
connection check cannot prove write access without a real upload.

The publisher parses assignments as literal data, never sources the file in a
shell, keeps authentication out of process arguments and URLs, checks HTTPS
certificates when HTTPS is configured, and refuses HTTP redirects. Use the final
server base URL, including any deployment subpath. An explicit HTTP URL is
supported for a local registry. Never enable HTTP tracing or print the file.

From the project root:

```sh
python3 scripts/publish-rpm.py --check
```

In a maintenance worktree pass `--credentials <project-root>/publish.env`, the
main checkout's file; do not copy it.
The source lock defaults to the checkout containing the publishing script, so
pass `--source-lock` explicitly when publishing another checkout's artifact.

## Build a separately tested RPM configuration

```sh
python3 build/linux/build-rpm.py --jobs 24 --rpm-release <release>
```

The default is the production `Release` configuration, using
`out/frankenbrowser-rpm-release`. The helper fetches the browser PGO profile
selected by the pinned Chromium `chrome/build/linux.pgo.txt` and the matching
V8 builtins profile. V8 metadata must match both its version and the revision
in Chromium DEPS. Downloads are cached without pruning older profiles.

Release explicitly enables `is_official_build`, ThinLTO, browser PGO
(`chrome_pgo_phase=2`) and V8 builtins optimization. It verifies the resolved GN
settings and exact profile paths after building and records them, along with
profile SHA256 hashes, in `build-configuration.json` in the output directory.
Private Brave keys remain optional; credential-dependent services retain their
existing behavior when keys are empty. Installed packages continue to update
through the RPM repository.

The helper aligns generated version files with Brave's package version, builds
the browser and focused suites, waits for those tests, then builds
`//chrome/installer/linux:stable_rpm`. Its output is
`frankenbrowser-<version>-<release>.<architecture>.rpm` in that output directory.
The release defaults to `1`; use the next release above the latest published
package for the same Brave version. The original project published releases up
to 1.102.8-11 to its own registry and built 1.102.8-12 without publishing it, so
this registry starts at 1.102.8-13 to stay above any of those installed locally. The GN output filename and RPM spec receive
the same release number, and the helper verifies the resulting package metadata.

`--configuration Static` remains available for development, using the existing
`out/frankenbrowser-rpm` by default. Component and Static builds do not fetch PGO
profiles. Optional product features follow the development helper's defaults
unless `--full-brave-features` is supplied. An enabled feature that requires a
private service key may still require that key.

Both packaged configurations explicitly disable developer `DCHECK`s and
expensive diagnostic checks. Chromium otherwise enables them for non-official
`Static` builds, allowing real websites to abort a renderer on a diagnostic
assertion. Reddit exposed this in Blink's inline text sizing cross-check
(`inline_node.cc`, calculated widths 2901 vs. 2894). This changes the packaged
assertion policy; it does not fix the underlying Blink sizing discrepancy.
Production `CHECK`s remain enabled, and the `Component` development build keeps
upstream assertion defaults. The original project's release 1.102.8-3 was the
first published RPM with this assertion policy.

The component build in `out/frankenbrowser` is retained. The build helpers share
the named `frankenbrowser-build` container and must run sequentially. Do not
launch this second build while the initial component build or its validation
continuation is still active. A new non-component configuration requires
substantial compilation even when the component build has finished.
The first validated `Static` RPM build, on a 32-thread, 32 GB workstation, used
16 compilation jobs. The release-3 assertion-policy change required a broad
rebuild; memory pressure required reducing concurrency, and it completed at
12 jobs after the heaviest browser compilation. Release 10 completed its
Static build with 20 jobs. Release 1.102.8-11 completed a full production
PGO/ThinLTO build with 24 compilation jobs on that host, followed by the focused
suites, an installed upgrade from release 10 and sandboxed smoke checks, before
the original project published it. Root revision
`1af8b286248cca0f975bf85a6b32edb309c96b2c` contains that build setup.
Choose concurrency from available memory on other machines or when sharing
resources. Interrupted builds retain completed objects and can resume with a
different `--jobs` value. ThinLTO linking can have a different memory peak from
ordinary compilation.

The Linux package identity is `frankenbrowser`, its executable is
`/opt/frankenbrowser/frankenbrowser`, and the command link is
`/usr/bin/frankenbrowser`. Its default profile is under
`${XDG_CONFIG_HOME:-~/.config}/frankenbrowser`, with channel suffixes when
applicable. It has separate desktop/policy paths and does not depend on
`brave-keyring`. Most browser interface branding is still inherited from Brave.
Stable RPMs use `frankenbrowser` for both `Static` and `Release` builds; other
packaged channels select their corresponding profile suffix through the launcher.
The maintainer contact uses a reserved `.invalid` placeholder until a project
contact is chosen; it does not direct Frankenbrowser package support to Brave.

The installed application does not use `scripts/run-frankenbrowser.py`.
Its menu entry runs `/usr/bin/frankenbrowser-stable`, which links to
`/opt/frankenbrowser/frankenbrowser-wrapper`. RPM registers `/usr/bin/frankenbrowser`
through the system alternatives mechanism to the channel launcher. These two
command paths must differ so alternatives cannot create a link to itself.
That Bash wrapper enables isolated
workspaces and starts the native `/opt/frankenbrowser/frankenbrowser` executable.
The wrapper has a separate filename so package staging cannot overwrite the ELF
binary. Non-stable channels use matching suffixed commands and install paths.

After installing a validated RPM, launch from the application menu or run:

```sh
frankenbrowser
frankenbrowser --user-data-dir=/path/to/frankenbrowser-data
```

Normal launches use the separate XDG Frankenbrowser profile. Enabled-feature
flags are merged with the workspace feature; explicit disable flags and other
browser arguments are preserved. Python is build tooling, not a runtime launcher
dependency. `build-rpm.py` checks the real installer layout and rendered wrapper
with `scripts/test-linux-package-launcher.py` before building. Its checks also run
real icon registration in a temporary directory. Full RPM install
and sandboxed startup validation remain required before publishing.

The initial RPM Release is `1`. If a different fork artifact keeps the same
Brave version, give it a new RPM Release through the pinned packaging pipeline.
Never delete the previous published package to reuse an identity.

```sh
python3 build/linux/build-rpm.py --jobs 24 --rpm-release <release>
```

Increment again for another changed artifact at this Brave version. A new Brave
version can start at Release `1`. Retain the release argument when rebuilding or
retrying packaging; old RPMs remain in the output directory.

## Validate the packaged artifact

Passing the source browser tests is necessary but does not prove a packaged
browser installs or starts. Before publication:

1. Run the policy, service, container and native browser suites against the exact
   implementation and build configuration used for the RPM.
2. Inspect `rpm -qp` metadata, requirements, file ownership and scriptlets. Check
   the package name, version, architecture, sandbox permissions and absence of
   conflicting Brave installation paths or repository setup. Verify that the
   package registers its desktop icons; the single-word package name needs
   xdg-utils' explicit vendor-prefix override.
3. Install the RPM with dependencies in a disposable RPM-based container or VM,
   suitable for the target openSUSE system. Do not install on the host or use an
   old RPM's installation result for the new artifact.
4. Start the installed executable as an unprivileged user with a disposable
   profile and the browser sandbox enabled. Check native workspace controls,
   Work/Home visibility and login separation, and restart behavior. The packaged
   application must find its own libraries and resources without using build
   directories. If sandbox restrictions in the test environment prevent this,
   use a suitable VM or report the failed validation; do not disable the sandbox.
5. Record the package SHA256, exact implementation/Chromium SHAs, configuration,
   logs and check results. Any source or RPM byte change invalidates that evidence.

Create a receipt template after packaging:

```sh
python3 scripts/publish-rpm.py path/to/frankenbrowser.rpm \
  --receipt-template > artifacts/rpm-validation.json
```

It contains the actual package metadata and hash, source SHAs, the configuration
and six false check fields. Set a field to JSON `true` only after that check
finishes successfully, with its log retained. `rpm_install` and `rpm_smoke`
refer to the installed package, not the source tree. The template imports
`build-configuration.json` when present and rejects a source/release mismatch.
A legacy build without that record defaults to `Static`; review its configuration
against the build evidence. Release publication requires the recorded official,
ThinLTO, browser PGO and V8 PGO settings. The publisher requires every check,
a non-component build and the exact selected source lock; a template alone is
not acceptable evidence.

## Publish and verify

First run the same checks without uploading:

```sh
python3 scripts/publish-rpm.py path/to/frankenbrowser.rpm \
  --validation-report artifacts/rpm-validation.json --dry-run
```

Publish the validated artifact:

```sh
python3 scripts/publish-rpm.py path/to/frankenbrowser.rpm \
  --validation-report artifacts/rpm-validation.json \
  --record artifacts/publication/last-published.json
```

The publisher uses authenticated HTTP PUT at the selected owner's native RPM
upload endpoint. Before writing it checks for an existing package at the same
name, RPM version/release, architecture and group. Matching existing content
returns `already_published` without another upload; different content fails.

After uploading it downloads the exact package route and verifies its complete
main RPM header and payload against the validated artifact. Gitea may re-sign an
RPM, changing its signature header and whole-file SHA256. The comparison permits
that signature-header change while requiring the main header and payload to
match. This is content verification, not a claim to have independently validated
the registry's signing key. The report retains the original whole-file hash and
the content hash used for the remote comparison.

A successful operation writes a publication receipt containing package metadata,
artifact hashes, registry location and timestamp. Credentials are not included.
Dry runs do not overwrite the last successful receipt. Server response bodies
are not printed, and failed or ambiguous uploads are not retried automatically.
If publication was interrupted, rerun the explicit command only after checking
the prior operation; the content check can recognize an identical remote package.

The script does not delete packages, overwrite conflicting versions, push Git,
create releases, add package repositories to the host or install software.

## Weekly job behavior

The automation follows [the upgrade runbook](upstream-upgrades.md), then builds
the non-component RPM, performs installed-package validation and publishes through
this command using the main checkout's `publish.env`. It saves both validation and
publication receipts in the run's artifact directory.

If no upstream update is eligible, it can process a current validated but
unpublished Frankenbrowser build without changing its source version. An
ahead-of-stable prototype is never downgraded merely to produce a package. No
eligible source update and no publication backlog is a no-op.

Publication failures are reported separately from source promotion. A locally
verified upgrade remains available even if the registry is temporarily
unreachable. Never report that a package was published merely because the local
upgrade or upload request succeeded; remote content verification must pass.

## Checks and upstream references

```sh
python3 scripts/test-publish-rpm.py
python3 scripts/test-upgrade-precheck.py
```

The publication tests use a local mock registry, including signature-header
changes, duplicates, conflicts, redirects, authentication and dry runs. A tiny
test RPM is built locally when `rpmbuild` is available and is never installed or
uploaded to the configured registry.

- [Gitea RPM registry protocol](https://docs.gitea.com/usage/packages/rpm/)
- [Gitea package ownership and permissions](https://docs.gitea.com/usage/packages/overview/)
- [Gitea RPM version parsing](https://github.com/go-gitea/gitea/blob/main/modules/packages/rpm/metadata.go)
- [Gitea RPM re-signing](https://github.com/go-gitea/gitea/blob/main/modules/packages/rpm/sign.go)
