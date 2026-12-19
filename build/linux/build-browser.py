#!/usr/bin/env python3
"""Compile Frankenbrowser with Brave's toolchain in a local Ubuntu container."""

import argparse
import json
from pathlib import Path
import re
import subprocess


CHROMIUM_UPDATER_ENDPOINT = 'https://update.googleapis.com/service/update2/json'
PRODUCTION_SETTINGS = {
    'is_official_build': True,
    'is_debug': False,
    'is_component_build': False,
    'use_thin_lto': True,
    'chrome_pgo_phase': 2,
    'v8_enable_builtins_optimization': True,
    'dcheck_always_on': False,
    'enable_expensive_dchecks': False,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--configuration', choices=['Component', 'Static', 'Release'], default='Component')
    parser.add_argument('--build-dir', help='Output directory name; Release defaults to frankenbrowser-release')
    parser.add_argument('--channel', default='release', choices=['release', 'beta', 'dev', 'nightly'])
    parser.add_argument('--rpm-release', type=int, help='Positive RPM release number')
    parser.add_argument('--target', help='Optional comma-separated Brave build targets')
    parser.add_argument('--build-image', action='store_true')
    parser.add_argument('--image-only', action='store_true', help='Build the container image and exit')
    parser.add_argument('--verify', action='store_true',
                        help='Build and run all focused workspace suites after the browser')
    parser.add_argument('--full-brave-features', action='store_true',
                        help='Include optional Brave product features in this development build')
    args = parser.parse_args()
    args.build_dir = args.build_dir or ('frankenbrowser-release'
                                       if args.configuration == 'Release' else 'frankenbrowser')
    if args.jobs < 1:
        parser.error('--jobs must be positive')
    if args.rpm_release is not None and args.rpm_release < 1:
        parser.error('--rpm-release must be positive')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.build_dir):
        parser.error('--build-dir must be a simple directory name')
    root = Path(__file__).resolve().parents[2]
    image = 'localhost/frankenbrowser-build:ubuntu24.04'
    if args.build_image or args.image_only:
        context = root / 'artifacts/container-build'
        context.mkdir(parents=True, exist_ok=True)
        for source, name in [(root / 'build/linux/Containerfile', 'Containerfile'),
                             (root / 'brave/src/build/install-build-deps.py',
                              'install-build-deps.py')]:
            (context / name).write_bytes(source.read_bytes())
        subprocess.run(['podman', 'build', '-t', image, str(context)], check=True)
        if args.image_only:
            return 0
    build = ['pnpm', 'run', 'build', args.configuration, '-C', args.build_dir,
             '--gn', 'use_mold:false', '--gn', 'symbol_level:1',
             '--use_remoteexec', 'false', '--ninja', f'j:{args.jobs}']
    if args.configuration != 'Component':
        # Non-official Static builds inherit Chromium's developer assertions.
        # Packaged browsers must not abort on diagnostic layout cross-checks.
        build += ['--gn', 'dcheck_always_on:false',
                  '--gn', 'enable_expensive_dchecks:false']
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
        profiles = None
        if args.configuration == 'Release':
            prepared = subprocess.run(
                ['podman', 'run', '--rm', '--userns=keep-id', '--security-opt=label=disable',
                 '-v', f'{root}:{root}', *private_files, '-w', str(root), image,
                 'python3', str(root / 'build/linux/prepare-release-profiles.py')],
                check=True, text=True, stdout=subprocess.PIPE)
            profiles = json.loads(prepared.stdout)
            # Brave disables PGO outside its private release environment. Override
            # that default explicitly, using the public, revision-matched profiles.
            build += ['--gn', 'chrome_pgo_phase:2', '--gn', 'use_thin_lto:true',
                      '--gn', 'v8_enable_builtins_optimization:true',
                      '--gn', f'pgo_data_path:{profiles["browser"]["gn_path"]}',
                      '--gn', f'v8_builtins_profiling_log_file:{profiles["v8"]["gn_path"]}',
                      # Installed RPMs continue to update through the RPM repository.
                      '--gn', 'enable_updater:false', '--gn', 'enable_update_notifications:false']
        subprocess.run(['podman', 'run', '--rm', '--name', 'frankenbrowser-build',
                        '--env', f'SISO_LIMITS=local={args.jobs},remote={args.jobs}',
                        '--userns=keep-id', '--security-opt=label=disable',
                        '-v', f'{root}:{root}', *private_files, '-w', str(root / 'brave/src/brave'),
                        image, *build], check=True)
        if args.configuration == 'Release':
            resolved = subprocess.run(
                ['podman', 'run', '--rm', '--userns=keep-id', '--security-opt=label=disable',
                 '-v', f'{root}:{root}', *private_files, '-w', str(root / 'brave/src'), image,
                 'buildtools/linux64/gn', 'args', f'out/{args.build_dir}', '--list', '--short'],
                check=True, text=True, stdout=subprocess.PIPE)
            settings = {}
            expected = {**PRODUCTION_SETTINGS,
                        'pgo_data_path': profiles['browser']['gn_path'],
                        'v8_builtins_profiling_log_file': profiles['v8']['gn_path']}
            for line in resolved.stdout.splitlines():
                name, separator, value = line.partition(' = ')
                if separator and name in expected:
                    settings[name] = json.loads(value)
            if settings != expected:
                raise RuntimeError(f'Release optimization settings do not match: {settings}')
            lock = json.loads((root / 'sources.lock.json').read_text())
            configuration = {
                'configuration': 'Release', 'component': False,
                'optimizations': settings, 'profiles': profiles,
                'rpm_release': args.rpm_release,
                'source': {'implementation': lock['implementation']['revision'],
                           'chromium': lock['engine_dependencies']['chromium']['revision']},
            }
            output = root / 'brave/src/out' / args.build_dir
            output.mkdir(parents=True, exist_ok=True)
            (output / 'build-configuration.json').write_text(json.dumps(configuration, indent=2) + '\n')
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
