#!/usr/bin/env python3
"""Run the focused workspace suites from the component browser build."""

import argparse
from pathlib import Path
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=['browser', 'service', 'containers', 'all'],
                        default='all')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = root / 'brave/src/out/frankenbrowser'
    targets = {'browser': ['workspace_browser_tests'],
               'service': ['workspace_service_tests'],
               'containers': ['workspace_container_tests'],
               'all': ['workspace_service_tests', 'workspace_container_tests',
                       'workspace_browser_tests']}[args.suite]
    missing = [target for target in targets if not (output / target).is_file()]
    if missing:
        raise SystemExit('Build the test executables first:\n'
                         'python3 build/linux/build-browser.py --target brave,'
                         + ','.join(targets))
    artifacts = root / 'artifacts'
    artifacts.mkdir(exist_ok=True)
    commands = []
    for target in targets:
        command = [str(output / target), '--test-launcher-jobs=1',
                   '--test-launcher-summary-output=' +
                   str(artifacts / (target + '-summary.json'))]
        if target == 'workspace_browser_tests':
            command = ['xvfb-run', '-a', *command,
                       '--gtest_filter=WorkspaceBrowserTest.*',
                       '--test-launcher-batch-limit=1', '--ozone-platform=x11']
        commands.append(shlex.join(command))
    subprocess.run(['podman', 'run', '--rm', '--userns=keep-id',
                    '--security-opt=label=disable', '--shm-size=1g',
                    '-v', f'{root}:{root}', '-w', str(root / 'brave/src'),
                    'localhost/frankenbrowser-build:ubuntu24.04',
                    'bash', '-c', 'set -e\n' + '\n'.join(commands)], check=True)


if __name__ == '__main__':
    main()
