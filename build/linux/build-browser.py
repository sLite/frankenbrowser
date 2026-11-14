#!/usr/bin/env python3
"""Compile Frankenbrowser with Brave's toolchain in a local Ubuntu container."""

import argparse
import json
from pathlib import Path
import re
import subprocess


CHROMIUM_UPDATER_ENDPOINT = 'https://update.googleapis.com/service/update2/json'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--configuration', choices=['Component', 'Static', 'Release'], default='Component')
    parser.add_argument('--build-dir', default='frankenbrowser')
    parser.add_argument('--channel', choices=['release', 'beta', 'dev', 'nightly'])
    parser.add_argument('--rpm-release', type=int, help='Positive RPM release number')
    parser.add_argument('--target', help='Optional comma-separated Brave build targets')
    parser.add_argument('--build-image', action='store_true')
    parser.add_argument('--verify', action='store_true',
                        help='Build and run all focused workspace suites after the browser')
    parser.add_argument('--full-brave-features', action='store_true',
                        help='Include optional Brave product features in this development build')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('--jobs must be positive')
    if args.rpm_release is not None and args.rpm_release < 1:
        parser.error('--rpm-release must be positive')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.build_dir):
        parser.error('--build-dir must be a simple directory name')
    root = Path(__file__).resolve().parents[2]
    image = 'localhost/frankenbrowser-build:ubuntu24.04'
    if args.build_image:
        context = root / 'artifacts/container-build'
        context.mkdir(parents=True, exist_ok=True)
        for source, name in [(root / 'build/linux/Containerfile', 'Containerfile'),
                             (root / 'brave/src/build/install-build-deps.py',
                              'install-build-deps.py')]:
            (context / name).write_bytes(source.read_bytes())
        subprocess.run(['podman', 'build', '-t', image, str(context)], check=True)
    build = ['pnpm', 'run', 'build', args.configuration, '-C', args.build_dir,
             '--gn', 'use_mold:false', '--gn', 'symbol_level:1',
             '--use_remoteexec', 'false', '--ninja', f'j:{args.jobs}']
    if args.configuration != 'Component':
        # Non-official Static builds inherit Chromium's developer assertions.
        # Packaged browsers must not abort on diagnostic layout cross-checks.
        build += ['--gn', 'dcheck_always_on:false',
                  '--gn', 'enable_expensive_dchecks:false']
    if args.channel:
        build += ['--channel', args.channel]
    if args.rpm_release is not None:
        build += ['--gn', f'frankenbrowser_rpm_release:{args.rpm_release}']
    if not args.full_brave_features:
        for feature in ['enable_ai_chat', 'enable_brave_wallet',
                        'enable_brave_rewards', 'enable_brave_news', 'enable_playlist',
                        'enable_tor', 'enable_psst', 'enable_brave_stats_updater',
                        'enable_local_ai']:
            build += ['--gn', f'{feature}:false']
    # Brave's component server rejects builds without its private service key.
    build += ['--gn', f'updater_prod_endpoint:{CHROMIUM_UPDATER_ENDPOINT}']
    # Brave's CLI expects Ninja-qualified names, without GN's leading //.
    targets = ([target.removeprefix('//') for target in args.target.split(',')]
               if args.target else ['brave'])
    if args.verify:
        targets += ['workspace_browser_tests', 'workspace_container_tests',
                    'workspace_service_tests']
    if args.target or args.verify:
        build += ['--target', ','.join(dict.fromkeys(targets))]
    # Brave currently only forwards its Siso job option in remote builds.
    # Set Siso's native limit as well for local compilation.
    private_files = []
    if (root / 'publish.env').exists():
        private_files = ['-v', f'/dev/null:{root / "publish.env"}:ro']
    state = root / 'artifacts/builds' / args.build_dir / 'status.json'
    state.parent.mkdir(parents=True, exist_ok=True)

    def record(status):
        temporary = state.with_suffix('.tmp')
        temporary.write_text(json.dumps({'status': status}) + '\n')
        temporary.replace(state)

    # Resource packs and shared libraries change before the executable links.
    # Keep the development launcher away from a partially updated output tree.
    record('building')
    final_status = 'failed'
    try:
        subprocess.run(['podman', 'run', '--rm', '--name', 'frankenbrowser-build',
                        '--env', f'SISO_LIMITS=local={args.jobs},remote={args.jobs}',
                        '--userns=keep-id', '--security-opt=label=disable',
                        '-v', f'{root}:{root}', *private_files, '-w', str(root / 'brave/src/brave'),
                        image, *build], check=True)
        if args.verify:
            subprocess.run(['python3', str(root / 'scripts/test-browser-workspaces.py'),
                            '--build-dir', args.build_dir],
                           check=True)
        final_status = 'ready' if 'brave' in targets else 'needs_browser_build'
    finally:
        record(final_status)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
