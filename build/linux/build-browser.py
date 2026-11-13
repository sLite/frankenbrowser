#!/usr/bin/env python3
"""Compile Frankenbrowser with Brave's toolchain in a local Ubuntu container."""

import argparse
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--target', help='Optional comma-separated Brave build targets')
    parser.add_argument('--build-image', action='store_true')
    parser.add_argument('--verify', action='store_true',
                        help='Build and run all focused workspace suites after the browser')
    parser.add_argument('--full-brave-features', action='store_true',
                        help='Include optional Brave product features in this development build')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('--jobs must be positive')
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
    build = ['pnpm', 'run', 'build', 'Component', '-C', 'frankenbrowser',
             '--gn', 'use_mold:false', '--gn', 'symbol_level:1',
             '--use_remoteexec', 'false', '--ninja', f'j:{args.jobs}']
    if not args.full_brave_features:
        for feature in ['enable_ai_chat', 'enable_brave_wallet',
                        'enable_brave_rewards', 'enable_brave_news', 'enable_playlist']:
            build += ['--gn', f'{feature}:false']
    targets = args.target.split(',') if args.target else ['brave']
    if args.verify:
        targets += ['workspace_browser_tests', 'workspace_container_tests',
                    'workspace_service_tests']
    if args.target or args.verify:
        build += ['--target', ','.join(dict.fromkeys(targets))]
    # Brave currently only forwards its Siso job option in remote builds.
    # Set Siso's native limit as well for local compilation.
    subprocess.run(['podman', 'run', '--rm', '--name', 'frankenbrowser-build',
                    '--env', f'SISO_LIMITS=local={args.jobs},remote={args.jobs}',
                    '--userns=keep-id', '--security-opt=label=disable',
                    '-v', f'{root}:{root}', '-w', str(root / 'brave/src/brave'),
                    image, *build], check=True)
    if args.verify:
        subprocess.run(['python3', str(root / 'scripts/test-browser-workspaces.py')],
                       check=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
