#!/usr/bin/env python3
"""Build and run workspace service tests in the supported Ubuntu container."""

import argparse
from pathlib import Path
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-image', action='store_true')
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--suite', choices=['service', 'containers', 'all'], default='all')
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
    gn = root / 'brave/src/buildtools/linux64/gn'
    if not gn.exists():
        gn = root / 'artifacts/tools/gn'
    if not gn.exists():
        raise SystemExit('GN is missing; finish dependency sync first.')
    output = 'out/franken-workspace-tests'
    gn_args = ('is_debug=true is_component_build=false '
               'clang_use_chrome_plugins=false use_remoteexec=false '
               'symbol_level=1 use_mold=false use_siso=true')
    targets = {'service': ['workspace_service_tests'],
               'containers': ['workspace_container_tests'],
               'all': ['workspace_service_tests', 'workspace_container_tests']}[args.suite]
    root_target = {'service': 'workspace_service_tests',
                   'containers': 'workspace_container_tests',
                   'all': 'workspace_tests'}[args.suite]
    commands = [
        [str(gn), 'gen', output,
         f'--root-target=//brave/components/frankenbrowser/workspaces:{root_target}',
         '--script-executable=/usr/bin/python3', f'--args={gn_args}'],
        ['python3', str(root / 'brave/src/brave/vendor/depot_tools/autoninja.py'),
         '-C', output, f'-j{args.jobs}', '--offline', *targets],
    ]
    commands += [[f'./{output}/{target}', '--test-launcher-jobs=1'] for target in targets]
    script = 'set -e\n' + '\n'.join(shlex.join(c) for c in commands)
    private_files = []
    if (root / 'publish.env').exists():
        private_files = ['-v', f'/dev/null:{root / "publish.env"}:ro']
    subprocess.run(['podman', 'run', '--rm', '--userns=keep-id',
                    '--env', f'SISO_LIMITS=local={args.jobs},remote={args.jobs}',
                    '--env', 'PYTHONPATH=' + ':'.join(str(root / 'brave/src' / path)
                        for path in ['brave/script', 'tools/grit/grit/extern',
                                     'brave/vendor/requests', 'build']),
                    '--security-opt=label=disable', '-v', f'{root}:{root}', *private_files,
                    '-w', str(root / 'brave/src'), image,
                    'bash', '-c', script], check=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
