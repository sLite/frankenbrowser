#!/usr/bin/python3
"""Prepare Brave Stable locally, build and test an isolated RPM, optionally publish it."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import subprocess
import sys

from release_common import LOCK, exclusive, read, save, sha
from release_evidence import collect
from release_server import Server, check_id
from release_source import discover, prepare, promote, snapshot
from release_worker import verify_inputs


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / 'artifacts/releases'


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='Resolve Stable pins without creating a job')
    mode.add_argument('--locked', action='store_true', help='Rebuild the current source lock')
    mode.add_argument('--resume', metavar='ID', help='Follow an existing job or retry its failed step')
    mode.add_argument('--status', metavar='ID', help='Inspect an existing job without restarting it')
    parser.add_argument('--jobs', type=int, help='Compile jobs, default 6')
    parser.add_argument('--rpm-release', type=int, help='RPM release number, default 1')
    parser.add_argument('--local', action='store_true', help='Use a local build workspace for debugging')
    parser.add_argument('--promote', action='store_true', help='Update root patches and lock after verification')
    parser.add_argument('--publish', action='store_true', help='Publish the verified RPM from this workstation')
    args = parser.parse_args()
    if (args.check or args.status) and (args.publish or args.promote):
        parser.error('Read-only modes cannot publish or promote')
    if args.resume or args.status or args.check:
        if args.local or args.jobs is not None or args.rpm_release is not None:
            parser.error('Set build options only when starting a new job')
    if any(v is not None and v < 1 for v in (args.jobs, args.rpm_release)):
        parser.error('Jobs and RPM release must be positive')
    return args


def start(args):
    update = None
    if not args.locked:
        lock = read(ROOT / LOCK)
        update = discover(lock)
        print(json.dumps(update, indent=2))
        if update['version'] == lock['brave_version']:
            print('NO_UPDATE')
            return None
        if args.check:
            print('UPDATE_AVAILABLE')
            return None
    identifier = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + secrets.token_hex(4)
    run = RUNS / identifier
    run.mkdir(mode=0o700, parents=True)
    snapshot(ROOT, run, {'jobs': args.jobs or 6, 'release': args.rpm_release or 1,
                         'local': args.local, 'update': update})
    return run


def status(run, plan):
    work = run / 'work'
    if not (work / 'job.json').exists():
        return {'status': 'preparing', 'path': str(run / 'prepare')}
    if (run / 'result/publication.json').exists():
        return read(run / 'result/publication.json')
    if (run / 'verified.json').exists():
        return read(run / 'verified.json')
    if plan['local']:
        return read(work / 'state.json') if (work / 'state.json').exists() else {'status': 'prepared'}
    server = Server(run)
    unit, state = server.inspect()
    return {'unit': unit, 'workspace': str(server.remote), 'worker': state}


def release(run, plan, args):
    prepare(run, plan)
    work = run / 'work'
    seal = run / 'inputs.json'
    if not seal.exists():
        save(seal, {'digest': sha(work / 'job.json')})
    digest = read(seal)['digest']
    job, lock = verify_inputs(work, digest)
    if job['run'] != run.name:
        raise ValueError('Run ID mismatch')
    server = None if plan['local'] else Server(run)
    result = run / 'worker-result.json'
    if not result.exists():
        if server:
            print(f'Build log on server {server.remote}/build.log', flush=True)
            state = server.follow()
        else:
            print(f'Local build log {work}/build.log', flush=True)
            subprocess.run([sys.executable, '-u', work / 'scripts/release_worker.py', digest],
                           cwd=work, check=True)
            state = read(work / 'state.json')
        save(result, state)
    command = collect(run, read(result), digest, server)
    verified = {'status': 'verified', 'version': lock['brave_version'], 'release': job['release'],
                'receipt': str(run / 'result/validation.json')}
    save(run / 'verified.json', verified)
    if args.promote and plan['update']:
        promote(ROOT, run, plan)
        print('Updated the local source lock and patches. Review the working tree.')
    if args.publish:
        subprocess.run([*command, '--credentials', ROOT / 'publish.env',
                        '--record', run / 'result/publication.json'], check=True)
    else:
        print(json.dumps(verified, indent=2))


def main():
    args = arguments()
    identifier = args.resume or args.status
    if identifier is not None:
        check_id(identifier)
        run = RUNS / identifier
        if run.is_symlink():
            raise ValueError('Invalid run path')
        plan = read(run / 'plan.json')
        if args.status:
            print(json.dumps(status(run, plan), indent=2))
            return
    else:
        run = start(args)
        if run is None:
            return
        plan = read(run / 'plan.json')
    print(f'Run {run.name} in {run}', flush=True)
    with exclusive(RUNS / 'controller.lock'):
        release(run, plan, args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as error:
        print(f'Release stopped. {error}', file=sys.stderr)
        sys.exit(1)
