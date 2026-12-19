"""Stage an allowlisted job and follow a transient systemd unit over SSH."""

from pathlib import Path
import json
import re
import shlex
import subprocess
import tempfile
import time

from release_common import RPM_DIR, read, sha


SSH = ['/usr/bin/ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
       '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3',
       '-i', '/home/daniel/git/infra/local-server/.local/ssh/server-investigation',
       'agentuser@server.local.slite.org']
AS_BUILDER = ['/usr/bin/sudo', '-n', '-H', '-u', 'daniel']
RELEASES = Path('/mnt/scratch/builds/frankenbrowser/artifacts/releases')


def ssh(command, **kwargs):
    return subprocess.run([*SSH, shlex.join(map(str, command))], check=True, **kwargs)


def check_id(identifier):
    if not re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}', identifier):
        raise ValueError('Invalid run ID')


class Server:
    def __init__(self, run):
        check_id(run.name)
        self.work = run / 'work'
        self.unit = 'frankenbrowser-' + run.name
        self.remote = RELEASES / run.name

    def inspect(self):
        # Query unit ownership separately from the worker state. A killed worker
        # can leave "running" on disk even though there is no process to follow.
        script = """
set -eu
/usr/bin/mountpoint -q /mnt/scratch
/usr/bin/systemctl show "$1.service" --property=ActiveState --value
if /usr/bin/test -d "$2"; then
    /usr/bin/sha256sum "$2/job.json"
    if /usr/bin/test -f "$2/state.json"; then /usr/bin/cat "$2/state.json"; fi
fi
"""
        output = ssh([*AS_BUILDER, '/usr/bin/bash', '-c', script, 'inspect', self.unit, self.remote],
                     stdout=subprocess.PIPE, text=True, timeout=40).stdout
        active, _, rest = output.partition('\n')
        if active not in ('active', 'activating', 'deactivating', 'failed', 'inactive'):
            raise RuntimeError(f'Unknown unit state {active}')
        if not rest:
            if active != 'inactive':
                raise RuntimeError('Unit exists without its staged job')
            return 'absent', {}
        checksum, _, state = rest.partition('\n')
        if checksum.split()[0] != sha(self.work / 'job.json'):
            raise ValueError('Server workspace belongs to different inputs')
        return active, json.loads(state or '{}')

    def stage(self):
        job = read(self.work / 'job.json')
        # A dropped transfer leaves a private temporary directory, never a runnable job.
        script = """
set -eu
/usr/bin/mountpoint -q /mnt/scratch
/usr/bin/mkdir -p -- "$2"
tmp=$(/usr/bin/mktemp -d "$2/.stage-XXXXXXXX")
/usr/bin/tar -xkf - -C "$tmp"
/usr/bin/mv -T --no-clobber "$tmp" "$1"
/usr/bin/test ! -d "$tmp"
"""
        with tempfile.TemporaryFile() as archive:
            subprocess.run(['/usr/bin/tar', '-cf', '-', '-C', self.work, '--',
                            'job.json', *job['files']], stdout=archive, check=True)
            archive.seek(0)
            ssh([*AS_BUILDER, '/usr/bin/bash', '-c', script, 'stage', self.remote, RELEASES],
                stdin=archive, timeout=300)

    def start(self):
        ssh(['/usr/bin/sudo', '-n', '/usr/bin/systemd-run', '--collect',
             '--unit=' + self.unit, '--uid=daniel', '--property=PAMName=login',
             '--property=Delegate=yes', '--working-directory=' + str(self.remote),
             '--setenv=HOME=/home/daniel', '--setenv=XDG_RUNTIME_DIR=/run/user/1000',
             '--setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus',
             '--setenv=PATH=/mnt/scratch/builds/tools/node/bin:/usr/bin:/bin',
             '/usr/bin/python3', '-u', self.remote / 'scripts/release_worker.py',
             sha(self.work / 'job.json')], timeout=45)

    def follow(self):
        active, state = self.inspect()
        if active == 'absent':
            self.stage()
            active, state = self.inspect()
        if active in ('failed', 'inactive') and state.get('status') != 'complete':
            self.start()
        previous = None
        while True:
            active, state = self.inspect()
            if state.get('step') != previous:
                previous = state.get('step')
                print(f'{self.unit} {previous}', flush=True)
            if active in ('failed', 'inactive'):
                if active == 'inactive' and state.get('status') == 'complete':
                    return state
                raise RuntimeError(f'Build stopped. Inspect {self.remote}/build.log before resuming.')
            if active == 'absent':
                raise RuntimeError('Missing server workspace')
            time.sleep(30)

    def download(self, name, destination):
        path = self.remote / 'brave/src/out' / RPM_DIR / name
        with destination.open('wb') as stream:
            ssh([*AS_BUILDER, '/usr/bin/cat', path], stdout=stream, timeout=900)
