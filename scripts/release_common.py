"""Shared file and source checks for a single isolated Stable build."""

import fcntl
import hashlib
import json
from contextlib import contextmanager
import re
import subprocess


BRAVE = 'https://github.com/brave/brave-core.git'
LOCK = 'sources.lock.json'
RPM_DIR = 'frankenbrowser-rpm-release'
SUITES = {'service': 'workspace_service_tests', 'containers': 'workspace_container_tests',
          'browser': 'workspace_browser_tests'}
BUILD_FILES = (
    'scripts/release_common.py', 'scripts/release_worker.py',
    'scripts/test-workspaces.py', 'scripts/test-browser-workspaces.py',
    'scripts/test-linux-package-launcher.py', 'scripts/run-frankenbrowser.py',
    'build/linux/Containerfile', 'build/linux/build-browser.py', 'build/linux/build-rpm.py',
    'build/linux/prepare-release-profiles.py',
)


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    temporary.replace(path)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@contextmanager
def exclusive(path):
    with path.open('a') as guard:
        try:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f'Another job owns {path}') from None
        yield


def base(lock):
    for repo in lock['repositories']:
        if repo['name'] == 'brave-core':
            return repo
    raise ValueError('Missing brave-core entry in source lock')


def patches(lock):
    names = lock['implementation']['patches']
    if (not names or len(set(names)) != len(names)
            or any(not re.fullmatch(r'patches/[A-Za-z0-9._-]+\.patch', name) for name in names)):
        raise ValueError('Invalid patch list')
    return names


def git(core, *args):
    return subprocess.check_output(['/usr/bin/git', '-C', core, *args], text=True).strip()


def check_core(core, lock):
    version = lock['brave_version']
    package = read(core / 'package.json')
    if (package['version'] != version or
            package['config']['projects']['chrome']['tag'] != lock['engine_dependencies']['chromium']['version']):
        raise ValueError('Unexpected Brave or Chromium version')
    if git(core, 'rev-parse', 'HEAD^{tree}') != lock['implementation']['tree']:
        raise ValueError('Brave implementation tree mismatch')
    if git(core, 'status', '--porcelain', '--untracked-files=no'):
        raise ValueError('Tracked Brave files have changed')


def replay(core, version, revision, series):
    if not (core / '.git').is_dir():
        if core.exists() and any(core.iterdir()):
            raise ValueError(f'Inspect incomplete checkout at {core}')
        subprocess.run(['/usr/bin/git', '-c', 'advice.detachedHead=false', 'clone', '--branch', 'v' + version, '--single-branch',
                        '--depth', '250', BRAVE, core], check=True)
    if git(core, 'rev-parse', f'refs/tags/v{version}^{{commit}}') != revision:
        raise ValueError('Stable tag moved')
    if (core / '.git/rebase-apply').exists():
        raise ValueError(f'Resolve the pending git am in {core}, then resume')
    if git(core, 'status', '--porcelain'):
        raise ValueError(f'Unexpected edits in {core}')
    if git(core, 'rev-parse', 'HEAD') == revision:
        if not git(core, 'branch', '--show-current'):
            git(core, 'switch', '-c', 'frankenbrowser')
        subprocess.run(['/usr/bin/git', '-C', core, '-c', 'user.name=Frankenbrowser Build',
                        '-c', 'user.email=build@localhost.invalid', 'am', *series], check=True)
    if git(core, 'rev-parse', f'HEAD~{len(series)}') != revision:
        raise ValueError('Patch count or base mismatch')
