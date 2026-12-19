#!/usr/bin/python3
"""Build a sealed job in its own workspace, locally or under systemd."""

import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys

from release_common import (BUILD_FILES, LOCK, RPM_DIR, SUITES, base, check_core, exclusive,
                            git, patches, read, replay, save, sha)


IMAGE = 'localhost/frankenbrowser-build:ubuntu24.04'
# CVE-2026-155242, Chromium M159 fix b5abc38941a9a85444cafe277cbcde4d80d82c54.
# Review a changed file before replacing its expected digest on a later Stable.
SECURITY_FILES = {
    'storage/browser/blob/mojo_blob_reader.cc':
        '920e4bc335b6250af1ea25bdd01550cace7988232bd677029bb4040619a339c7',
    'storage/browser/blob/blob_impl_unittest.cc':
        '0bed85dab63e6daa1d0c82d8d232ea97b9657bd6d29816208acbaf0681a9cdad',
}


def verify_inputs(root, digest):
    if sha(root / 'job.json') != digest:
        raise ValueError('Job manifest mismatch')
    job = read(root / 'job.json')
    lock = read(root / LOCK)
    if set(job['files']) != {LOCK, *BUILD_FILES, *patches(lock)}:
        raise ValueError('Unexpected job inputs')
    for name, expected in job['files'].items():
        if sha(root / name) != expected:
            raise ValueError(f'Job input changed at {name}')
    return job, lock


def verify_sources(root, lock):
    src = root / 'brave/src'
    check_core(src / 'brave', lock)
    if git(src, 'rev-parse', 'HEAD') != lock['engine_dependencies']['chromium']['revision']:
        raise ValueError('Chromium revision mismatch')
    for name, expected in SECURITY_FILES.items():
        if sha(src / name) != expected:
            raise ValueError(f'Review CVE-2026-155242 before building. Changed file {name}')
    print('Checked implementation tree, Chromium revision and CVE-2026-155242')


def summaries(folder):
    results = {}
    for suite, target in SUITES.items():
        path = folder / (target + '-summary.json')
        data = read(path)
        # Chromium reports PRE_ restart stages under the final test's result.
        expected = {re.sub(r'\.(?:PRE_)+', '.', name) for name in data['all_tests']}
        iterations = data['per_iteration_data']
        if not expected or not iterations or data.get('disabled_tests'):
            raise ValueError(f'Missing or disabled {suite} tests')
        for iteration in iterations:
            if set(iteration) != expected:
                raise ValueError(f'Incomplete {suite} summary')
            for name, attempts in iteration.items():
                if not attempts or any(test['status'] != 'SUCCESS' for test in attempts):
                    raise ValueError(f'Failed, retried or skipped test in {suite} {name}')
        results[suite] = {'sha256': sha(path), 'cases': len(expected),
                          'listed_with_restart_stages': len(data['all_tests'])}
    return results


def policy(root):
    compiler = root / 'brave/src/third_party/llvm-build/Release+Asserts/bin/clang++'
    counts = {}
    for mode, flags in [('plain', []), ('sanitized', ['--sanitize'])]:
        output = subprocess.check_output([
            '/usr/bin/podman', 'run', '--rm', '--userns=keep-id', '--security-opt=label=disable',
            '-v', f'{root}:{root}', '-w', root, IMAGE, '/usr/bin/python3',
            root / 'scripts/test-workspaces.py', '--compiler', compiler, *flags], text=True)
        print(output, end='')
        match = re.search(r'^([1-9]\d*) workspace policy tests passed$', output, re.M)
        if not match:
            raise ValueError(f'Missing {mode} policy results')
        counts[mode] = int(match[1])
    if counts['plain'] != counts['sanitized']:
        raise ValueError('Policy test counts differ')
    return counts


def skips(log):
    # Chromium can report SUCCESS in JSON for a GoogleTest GTEST_SKIP().
    skipped = set()
    with log.open(errors='replace') as lines:
        for line in lines:
            match = re.search(r'\[\s*SKIPPED\s*\] (\S+)', line)
            if match and not match[1].isdigit():
                skipped.add(match[1])
    unexpected = skipped - {'WorkspaceBrowserTest.SemanticTabSearchStaysInsideWorkspace'}
    if unexpected:
        raise ValueError(f'Unexpected skipped tests {sorted(unexpected)}')
    return sorted(skipped)


def run_tests(root, job, production):
    attempt = secrets.token_hex(8)
    if production:
        script = root / 'build/linux/build-rpm.py'
        flags = ['--configuration', 'Release', '--rpm-release', str(job['release'])]
        directory = RPM_DIR
    else:
        script = root / 'build/linux/build-browser.py'
        flags = ['--verify', '--channel', 'release']
        directory = 'frankenbrowser'
    log = root / f'{directory}-{attempt}.log'
    print(f'Build and test output in {log}', flush=True)
    with log.open('xb') as stream:
        subprocess.run([sys.executable, script, '--jobs', str(job['jobs']), *flags],
                       env=dict(os.environ, FRANKEN_TEST_ATTEMPT=attempt), cwd=root,
                       stdout=stream, stderr=subprocess.STDOUT, check=True)
    return {'attempt': attempt, 'skipped': skips(log), 'log_sha256': sha(log),
            'suites': summaries(root / 'artifacts/tests' / directory / attempt)}


def rpm_name(lock, job):
    return f'frankenbrowser-{lock["brave_version"]}-{job["release"]}.x86_64.rpm'


def build(root, digest, state):
    job, lock = verify_inputs(root, digest)
    src = root / 'brave/src'
    core = src / 'brave'
    completed = state['completed']

    def step(name):
        print(f'Starting {name}')
        state['step'] = name
        save(root / 'state.json', state)

    step('preflight')
    active = subprocess.check_output(['/usr/bin/podman', 'ps', '--format', '{{.Names}}'], text=True)
    if 'frankenbrowser-build' in active.splitlines():
        raise RuntimeError('Another browser build is active')
    if 'checkout' not in completed:
        step('checkout')
        replay(core, lock['brave_version'], base(lock)['revision'], [root / n for n in patches(lock)])
        check_core(core, lock)
        completed['checkout'] = git(core, 'rev-parse', 'HEAD')
    check_core(core, lock)
    if 'sync' not in completed:
        step('sync')
        action = 'sync' if (src / '.git').is_dir() else 'init'
        pnpm = shutil.which('pnpm')
        if not pnpm:
            raise RuntimeError('pnpm is missing from the build environment')
        subprocess.run([pnpm, '--dir', core, 'run', action], check=True, cwd=root)
        verify_sources(root, lock)
        completed['sync'] = git(src, 'rev-parse', 'HEAD')
    verify_sources(root, lock)
    step('image')
    image = subprocess.run(['/usr/bin/podman', 'image', 'exists', IMAGE], check=False)
    if image.returncode == 1:
        subprocess.run([sys.executable, root / 'build/linux/build-browser.py', '--image-only'],
                       check=True, cwd=root)
    else:
        image.check_returncode()
    if 'policy' not in completed:
        step('policy')
        completed['policy'] = policy(root)
    if 'component' not in completed:
        step('component')
        completed['component'] = run_tests(root, job, False)
    step('rpm')
    verify_sources(root, lock)
    production = run_tests(root, job, True)
    verify_sources(root, lock)
    verify_inputs(root, digest)
    out = src / 'out' / RPM_DIR
    files = {name: sha(out / name) for name in (rpm_name(lock, job), 'build-configuration.json')}
    completed['rpm'] = production
    state.update(status='complete', files=files)


def execute(root, digest):
    state_file = root / 'state.json'
    state = read(state_file) if state_file.exists() else {'digest': digest, 'completed': {}}
    if state['digest'] != digest:
        raise ValueError('Cannot resume a different job')
    if state.get('status') == 'complete':
        return
    state.update(status='running', step='waiting for build slot')
    save(state_file, state)
    try:
        # All workspaces on this host share one named Podman build container.
        with exclusive(Path('/run/user') / str(os.getuid()) / 'frankenbrowser-build.lock'):
            build(root, digest, state)
    except BaseException:
        state['status'] = 'failed'
        raise
    finally:
        save(state_file, state)


if __name__ == '__main__':
    workspace = Path(__file__).resolve().parents[1]
    os.environ.update(GCLIENT_JOBS='4', PYTHONUNBUFFERED='1')
    for key in ('APPIMAGE', 'APPDIR'):
        os.environ.pop(key, None)
    with exclusive(workspace / 'worker.lock'), (workspace / 'build.log').open('a') as log:
        os.dup2(log.fileno(), 1)
        os.dup2(log.fileno(), 2)
        execute(workspace, sys.argv[1])
