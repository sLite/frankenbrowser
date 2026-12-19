"""Collect production artifacts and turn verified worker results into a publisher receipt."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from release_common import LOCK, RPM_DIR, SUITES, read, save, sha
from release_worker import rpm_name, verify_inputs


PUBLISHER = Path(__file__).with_name('publish-rpm.py').resolve()


def inspect_rpm(path):
    def query(*args):
        return subprocess.check_output(['/usr/bin/rpm', '-qp', *args, path], text=True, timeout=60)

    subprocess.run(['/usr/bin/rpm', '-K', path], check=True, timeout=120)
    files = query('--qf', '[%{FILEMODES:perms} %{FILEUSERNAME} %{FILENAMES}\n]').splitlines()
    required = {'-rwsr-xr-x root /opt/frankenbrowser/chrome-sandbox',
                '-rwxr-xr-x root /opt/frankenbrowser/frankenbrowser',
                '-rwxr-xr-x root /usr/bin/frankenbrowser'}
    if not required.issubset(files) or any(' /opt/brave' in line.lower() for line in files):
        raise ValueError('Unexpected browser layout, ownership or sandbox mode')
    scripts = query('--scripts')
    if ('install --novendor' not in scripts or
            re.search(r'^\s*(?:source|\.)\s+"\$DEFAULTS_FILE"', scripts, re.M)
            or 'brave-keyring' in query('--requires')):
        raise ValueError('Review RPM dependencies, icon registration and repository setup')


def check_results(state, lock, digest):
    if state['digest'] != digest or state['status'] != 'complete':
        raise ValueError('Missing successful result for these exact inputs')
    done = state['completed']
    if (done['sync'] != lock['engine_dependencies']['chromium']['revision']
            or not re.fullmatch('[a-f0-9]{40}', done['checkout'])):
        raise ValueError('Unexpected source revisions')
    policy = done['policy']
    if policy['plain'] <= 0 or policy['plain'] != policy['sanitized']:
        raise ValueError('Missing policy test evidence')
    for stage in ('component', 'rpm'):
        attempt = done[stage]
        if (not re.fullmatch('[a-f0-9]{64}', attempt['log_sha256'])
                or attempt['skipped'] not in ([], ['WorkspaceBrowserTest.SemanticTabSearchStaysInsideWorkspace'])):
            raise ValueError(f'Invalid {stage} log or unexpected skip')
        suites = attempt['suites']
        if set(suites) != set(SUITES):
            raise ValueError(f'Incomplete {stage} test results')
        for result in suites.values():
            if result['cases'] < 1 or not re.fullmatch('[0-9a-f]{64}', result['sha256']):
                raise ValueError(f'Invalid {stage} test evidence')
    return {'policy': True, **{key: True for key in done['rpm']['suites']}}


def collect(run, state, digest, server):
    work = run / 'work'
    job, lock = verify_inputs(work, digest)
    checks = check_results(state, lock, digest)
    folder = run / 'result'
    folder.mkdir(exist_ok=True)
    package = folder / rpm_name(lock, job)
    for name in (package.name, 'build-configuration.json'):
        expected = state['files'][name]
        target = folder / name
        if target.exists() and sha(target) == expected:
            continue
        partial = target.with_suffix('.partial')
        if server:
            server.download(name, partial)
        else:
            shutil.copyfile(work / 'brave/src/out' / RPM_DIR / name, partial)
        if sha(partial) != expected:
            raise ValueError(f'Transfer checksum mismatch for {name}')
        partial.replace(target)
    inspect_rpm(package)
    command = [sys.executable, PUBLISHER, package, '--source-lock', work / LOCK]
    receipt = json.loads(subprocess.check_output([*command, '--receipt-template'], text=True))
    metadata = receipt['rpm']
    if (receipt['build']['configuration'] != 'Release' or metadata['architecture'] != 'x86_64'
            or metadata['epoch'] != '0' or metadata['release'] != str(job['release'])
            or receipt['rpm_sha256'] != state['files'][package.name]):
        raise ValueError('Unexpected production artifact')
    receipt.update(checks=checks, evidence=state)
    report = folder / 'validation.json'
    save(report, receipt)
    command.extend(['--validation-report', report])
    subprocess.run([*command, '--verify-only'], check=True)
    return command
